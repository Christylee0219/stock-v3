from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from urllib.request import Request, urlopen
from urllib.parse import urlparse, parse_qs, quote
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
import xml.etree.ElementTree as ET
import json, re, os, webbrowser, threading

os.chdir(os.path.dirname(os.path.abspath(__file__)))
UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}


def fetch_yahoo_news(symbol):
  items = []
  url = (
      'https://query1.finance.yahoo.com/v1/finance/search?q='
      + quote(symbol, safe='')
      + '&newsCount=10&quotesCount=0'
  )
  req = Request(url, headers={**UA, 'Accept': 'application/json'})
  with urlopen(req, timeout=15) as r:
    data = json.load(r)
  for n in data.get('news', []):
    ts = n.get('providerPublishTime') or 0
    pub_iso = (
        datetime.fromtimestamp(ts, tz=timezone(timedelta(hours=8))).strftime('%Y-%m-%d %H:%M')
        if ts
        else ''
    )
    items.append({
        'title': n.get('title', ''),
        'link': n.get('link', ''),
        'publisher': n.get('publisher', 'Yahoo Finance'),
        'publishedAt': pub_iso,
        'ts': ts,
        'source': 'Yahoo Finance',
    })
  return items


def fetch_google_news(symbol, market):
  items = []
  base = re.sub(r'\.(TW|TWO)$', '', symbol)
  is_tw = market == 'TW' or symbol.endswith(('.TW', '.TWO')) or base.isdigit()
  if is_tw:
    q = f'{base} 台股'
    url = f'https://news.google.com/rss/search?q={quote(q)}&hl=zh-TW&gl=TW&ceid=TW:zh-Hant'
  else:
    q = f'{base} stock'
    url = f'https://news.google.com/rss/search?q={quote(q)}&hl=en-US&gl=US&ceid=US:en'
  req = Request(url, headers=UA)
  with urlopen(req, timeout=15) as r:
    xml_bytes = r.read()
  root = ET.fromstring(xml_bytes)
  tz_tw = timezone(timedelta(hours=8))
  for item in root.findall('.//item')[:12]:
    title = (item.findtext('title') or '').strip()
    link = (item.findtext('link') or '').strip()
    pub_raw = (item.findtext('pubDate') or '').strip()
    src_el = item.find('source')
    publisher = (src_el.text or '').strip() if src_el is not None and src_el.text else 'Google News'
    ts = 0
    pub_iso = pub_raw
    if pub_raw:
      try:
        dt = parsedate_to_datetime(pub_raw)
        ts = int(dt.timestamp())
        pub_iso = dt.astimezone(tz_tw).strftime('%Y-%m-%d %H:%M')
      except Exception:
        pass
    if title and link:
      items.append({
          'title': title,
          'link': link,
          'publisher': publisher,
          'publishedAt': pub_iso,
          'ts': ts,
          'source': 'Google News',
      })
  return items


class Handler(SimpleHTTPRequestHandler):

  def send_json(self, status, payload):
    b = json.dumps(payload, ensure_ascii=False).encode('utf-8')
    self.send_response(status)
    self.send_header('Content-Type', 'application/json; charset=utf-8')
    self.send_header('Cache-Control', 'no-store')
    self.end_headers()
    self.wfile.write(b)

  def do_GET(self):
    u = urlparse(self.path)
    if u.path == '/api/history':
      self.handle_history(u)
    elif u.path == '/api/news':
      self.handle_news(u)
    else:
      super().do_GET()

  def handle_history(self, u):
    try:
      symbol = parse_qs(u.query).get('symbol', [''])[0].upper()
      if not re.fullmatch(r'[A-Z0-9][A-Z0-9.\-]{0,19}', symbol):
        raise ValueError('股票代號格式錯誤')
      req = Request(
          'https://query1.finance.yahoo.com/v8/finance/chart/'
          + quote(symbol, safe='')
          + '?range=1y&interval=1d&events=div%2Csplits',
          headers={**UA, 'Accept': 'application/json'},
      )
      with urlopen(req, timeout=20) as r:
        data = json.load(r)
      result = data['chart']['result'][0]
      meta = result['meta']
      q = result['indicators']['quote'][0]
      from zoneinfo import ZoneInfo

      try:
        tz = ZoneInfo(meta['exchangeTimezoneName'])
      except Exception:
        tz = timezone(timedelta(seconds=meta.get('gmtoffset', 0)))
      rows = []
      end = meta.get('currentTradingPeriod', {}).get('regular', {}).get('end')
      now = datetime.now(tz)
      for i, t in enumerate(result['timestamp']):
        vals = [q[k][i] for k in ('open', 'high', 'low', 'close', 'volume')]
        if any(x is None for x in vals):
          continue
        day = datetime.fromtimestamp(t, tz).date()
        if day == now.date() and (not end or now.timestamp() < end):
          continue
        rows.append([str(day), *vals])
      out = {
          'symbol': symbol,
          'currency': meta.get('currency'),
          'rows': rows,
          'source': 'Yahoo Finance（日線，可能延遲；未做股息還原）',
      }
      status = 200
    except Exception as e:
      out = {'error': str(e)}
      status = 502
    self.send_json(status, out)

  def handle_news(self, u):
    try:
      qs = parse_qs(u.query)
      symbol = qs.get('symbol', [''])[0].strip().upper()
      market = qs.get('market', [''])[0].strip().upper()
      if not re.fullmatch(r'[A-Z0-9][A-Z0-9.\-]{0,19}', symbol):
        raise ValueError('股票代號格式錯誤')
      all_items = []
      sources_used = []
      errors = []
      yf_sym = (
          symbol + '.TW'
          if market == 'TW' and '.' not in symbol and symbol.isdigit()
          else symbol
      )
      for name, fn in (
          ('Google News', lambda: fetch_google_news(symbol, market)),
          ('Yahoo Finance', lambda: fetch_yahoo_news(yf_sym)),
      ):
        try:
          res = fn()
          if res:
            all_items.extend(res)
            sources_used.append(name)
        except Exception as ex:
          errors.append(f'{name}: {ex}')
      if not all_items and errors:
        raise RuntimeError('；'.join(errors))
      seen = set()
      deduped = []
      for it in sorted(all_items, key=lambda x: x.get('ts', 0), reverse=True):
        key = it['title'].lower()
        if key in seen:
          continue
        seen.add(key)
        deduped.append(it)
      now_str = datetime.now(timezone(timedelta(hours=8))).strftime('%Y-%m-%d %H:%M:%S')
      out = {
          'symbol': symbol,
          'items': deduped[:15],
          'sources': sources_used,
          'fetchedAt': now_str,
      }
      status = 200
    except Exception as e:
      out = {'error': str(e)}
      status = 502
    self.send_json(status, out)


if __name__ == '__main__':
  is_cloud = 'PORT' in os.environ
  port = int(os.environ.get('PORT', '8765'))
  host = '0.0.0.0' if is_cloud else '127.0.0.1'
  server = ThreadingHTTPServer((host, port), Handler)
  print(f'開啟 http://{host}:{port}/ ，關閉視窗即停止服務')
  if not is_cloud:
    threading.Timer(1, lambda: webbrowser.open(f'http://127.0.0.1:{port}/')).start()
  server.serve_forever()
