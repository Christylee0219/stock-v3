from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from http.cookiejar import CookieJar
from urllib.request import Request, urlopen, build_opener, HTTPCookieProcessor
from urllib.parse import urlparse, parse_qs, quote
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
import xml.etree.ElementTree as ET
import json, re, os, webbrowser, threading, time

os.chdir(os.path.dirname(os.path.abspath(__file__)))
UA = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36'
}

_yf_lock = threading.Lock()
_yf_auth = {'opener': None, 'crumb': None, 'ts': 0}


def get_yf_session(force=False):
  with _yf_lock:
    now = time.time()
    if not force and _yf_auth['crumb'] and now - _yf_auth['ts'] < 1800:
      return _yf_auth['opener'], _yf_auth['crumb']
    cj = CookieJar()
    opener = build_opener(HTTPCookieProcessor(cj))
    try:
      req1 = Request('https://fc.yahoo.com', headers=UA)
      opener.open(req1, timeout=10).read()
    except Exception:
      pass
    req2 = Request('https://query1.finance.yahoo.com/v1/test/getcrumb', headers=UA)
    with opener.open(req2, timeout=10) as r:
      crumb = r.read().decode('utf-8', errors='ignore').strip()
    if crumb:
      _yf_auth['opener'] = opener
      _yf_auth['crumb'] = crumb
      _yf_auth['ts'] = now
    return opener, crumb


def raw_val(obj):
  if isinstance(obj, dict):
    return obj.get('raw', obj.get('fmt'))
  return obj


def fetch_intraday(symbol):
  url = (
      'https://query1.finance.yahoo.com/v8/finance/chart/'
      + quote(symbol, safe='')
      + '?range=5d&interval=15m'
  )
  req = Request(url, headers={**UA, 'Accept': 'application/json'})
  with urlopen(req, timeout=12) as r:
    data = json.load(r)
  res = data['chart']['result'][0]
  meta = res['meta']
  q = res['indicators']['quote'][0]
  ts_list = res.get('timestamp') or []
  if not ts_list:
    return None
  offset = meta.get('gmtoffset', 0)
  tz = timezone(timedelta(seconds=offset))
  latest_day = datetime.fromtimestamp(ts_list[-1], tz).date()
  day_bars = []
  for i, t in enumerate(ts_list):
    d = datetime.fromtimestamp(t, tz).date()
    if d != latest_day:
      continue
    vals = [q[k][i] for k in ('open', 'high', 'low', 'close', 'volume')]
    if any(x is None for x in vals):
      continue
    day_bars.append(vals)
  if not day_bars:
    return None
  tpv = sum(((b[1] + b[2] + b[3]) / 3.0) * b[4] for b in day_bars)
  vol_sum = sum(b[4] for b in day_bars)
  vwap = tpv / vol_sum if vol_sum > 0 else day_bars[-1][3]
  open_p = day_bars[0][0]
  high_p = max(b[1] for b in day_bars)
  low_p = min(b[2] for b in day_bars)
  close_p = day_bars[-1][3]
  prev_close = meta.get('chartPreviousClose') or meta.get('previousClose') or open_p
  chg_pct = ((close_p / prev_close) - 1) * 100 if prev_close else 0
  return {
      'date': str(latest_day),
      'open': round(open_p, 4),
      'high': round(high_p, 4),
      'low': round(low_p, 4),
      'price': round(close_p, 4),
      'vwap': round(vwap, 4),
      'prevClose': round(prev_close, 4),
      'changePct': round(chg_pct, 2),
      'volume': int(vol_sum),
  }


def fetch_tw_institutional(stock_id):
  start_dt = (datetime.now(timezone(timedelta(hours=8))) - timedelta(days=14)).strftime('%Y-%m-%d')
  url = (
      'https://api.finmindtrade.com/api/v4/data?dataset=TaiwanStockInstitutionalInvestorsBuySell'
      + f'&data_id={quote(stock_id)}&start_date={start_dt}'
  )
  req = Request(url, headers={**UA, 'Accept': 'application/json'})
  with urlopen(req, timeout=12) as r:
    data = json.load(r)
  rows = data.get('data') or []
  by_date = {}
  for row in rows:
    d = row.get('date')
    name = row.get('name', '')
    net = (row.get('buy', 0) or 0) - (row.get('sell', 0) or 0)
    if not d:
      continue
    rec = by_date.setdefault(d, {'date': d, 'foreign': 0, 'trust': 0, 'dealer': 0})
    if 'Foreign_Investor' in name or 'Foreign_Dealer' in name:
      rec['foreign'] += net
    elif 'Investment_Trust' in name:
      rec['trust'] += net
    elif 'Dealer' in name:
      rec['dealer'] += net
  sorted_days = [by_date[k] for k in sorted(by_date.keys(), reverse=True)][:5]
  return sorted_days


def fetch_twse_valuation(stock_id):
  url = 'https://openapi.twse.com.tw/v1/exchangeReport/BWIBBU_ALL'
  req = Request(url, headers={**UA, 'Accept': 'application/json'})
  with urlopen(req, timeout=12) as r:
    rows = json.load(r)
  for row in rows:
    if row.get('Code') == stock_id:
      return {
          'name': row.get('Name'),
          'pe': float(row['PEratio']) if row.get('PEratio') else None,
          'pb': float(row['PBratio']) if row.get('PBratio') else None,
          'yieldPct': float(row['DividendYield']) if row.get('DividendYield') else None,
      }
  return None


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
    elif u.path == '/api/fundamentals':
      self.handle_fundamentals(u)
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
      intraday = None
      try:
        intraday = fetch_intraday(symbol)
      except Exception:
        pass
      out = {
          'symbol': symbol,
          'currency': meta.get('currency'),
          'shortName': meta.get('shortName') or meta.get('longName') or symbol,
          'rows': rows,
          'intraday': intraday,
          'source': 'Yahoo Finance（日線＋盤中15分K，可能延遲；未做股息還原）',
      }
      status = 200
    except Exception as e:
      out = {'error': str(e)}
      status = 502
    self.send_json(status, out)

  def handle_fundamentals(self, u):
    try:
      qs = parse_qs(u.query)
      symbol = qs.get('symbol', [''])[0].strip().upper()
      market = qs.get('market', [''])[0].strip().upper()
      if not re.fullmatch(r'[A-Z0-9][A-Z0-9.\-]{0,19}', symbol):
        raise ValueError('股票代號格式錯誤')
      base = re.sub(r'\.(TW|TWO)$', '', symbol)
      is_tw = market == 'TW' or symbol.endswith(('.TW', '.TWO')) or base.isdigit()

      summary_data = {}
      sources = []
      modules = 'assetProfile,financialData,defaultKeyStatistics,summaryDetail,majorHoldersBreakdown,price'
      for attempt in range(2):
        try:
          opener, crumb = get_yf_session(force=(attempt > 0))
          qs_url = (
              'https://query2.finance.yahoo.com/v10/finance/quoteSummary/'
              + quote(symbol, safe='')
              + f'?modules={modules}&crumb={quote(crumb)}'
          )
          req = Request(qs_url, headers={**UA, 'Accept': 'application/json'})
          with opener.open(req, timeout=15) as r:
            res = json.load(r)
          summary_data = (res.get('quoteSummary', {}).get('result') or [{}])[0]
          if summary_data:
            sources.append('Yahoo Finance 基本面/籌碼')
          break
        except Exception:
          continue

      profile = summary_data.get('assetProfile') or {}
      fin = summary_data.get('financialData') or {}
      stats = summary_data.get('defaultKeyStatistics') or {}
      detail = summary_data.get('summaryDetail') or {}
      holders = summary_data.get('majorHoldersBreakdown') or {}
      price_info = summary_data.get('price') or {}

      twse_val = None
      tw_inst = []
      if is_tw:
        try:
          twse_val = fetch_twse_valuation(base)
          if twse_val:
            sources.append('TWSE 證交所')
        except Exception:
          pass
        try:
          tw_inst = fetch_tw_institutional(base)
          if tw_inst:
            sources.append('FinMind 三大法人')
        except Exception:
          pass

      trailing_pe = raw_val(detail.get('trailingPE')) or (twse_val.get('pe') if twse_val else None)
      eps = raw_val(stats.get('trailingEps'))
      if not eps and trailing_pe and raw_val(fin.get('currentPrice')):
        eps = raw_val(fin.get('currentPrice')) / trailing_pe

      out = {
          'symbol': symbol,
          'name': (
              (twse_val.get('name') if twse_val else None)
              or price_info.get('longName')
              or price_info.get('shortName')
              or symbol
          ),
          'sector': profile.get('sector') or '',
          'industry': profile.get('industry') or '',
          'metrics': {
              'revenueGrowth': raw_val(fin.get('revenueGrowth')),
              'earningsGrowth': raw_val(fin.get('earningsGrowth')),
              'eps': round(eps, 2) if isinstance(eps, (int, float)) else None,
              'forwardEps': raw_val(stats.get('forwardEps')),
              'grossMargins': raw_val(fin.get('grossMargins')),
              'operatingMargins': raw_val(fin.get('operatingMargins')),
              'roe': raw_val(fin.get('returnOnEquity')),
              'freeCashflow': raw_val(fin.get('freeCashflow')),
              'operatingCashflow': raw_val(fin.get('operatingCashflow')),
              'trailingPE': round(trailing_pe, 2) if isinstance(trailing_pe, (int, float)) else None,
              'forwardPE': raw_val(stats.get('forwardPE')) or raw_val(detail.get('forwardPE')),
              'pb': raw_val(stats.get('priceToBook')) or (twse_val.get('pb') if twse_val else None),
              'debtToEquity': raw_val(fin.get('debtToEquity')),
              'currentRatio': raw_val(fin.get('currentRatio')),
              'dividendYield': (
                  raw_val(detail.get('dividendYield'))
                  or (twse_val['yieldPct'] / 100.0 if twse_val and twse_val.get('yieldPct') else None)
              ),
              'targetMeanPrice': raw_val(fin.get('targetMeanPrice')),
              'recommendationKey': fin.get('recommendationKey'),
          },
          'chips': {
              'insidersPct': raw_val(holders.get('insidersPercentHeld')),
              'institutionsPct': raw_val(holders.get('institutionsPercentHeld')),
              'shortPctFloat': raw_val(stats.get('shortPercentOfFloat')),
              'shortRatio': raw_val(stats.get('shortRatio')),
              'twInstitutional': tw_inst,
          },
          'sources': sources,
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
