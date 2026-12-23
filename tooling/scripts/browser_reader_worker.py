"""Normal Chromium navigation; no challenge bypass or private website APIs."""
import json,sys,time
from urllib.parse import urlsplit
from network_policy import browser_options
from fetch_document import validate_url
from oboe_limits import HELPER_DOCUMENT_BYTES,REDIRECTS
from helper_user_agent import browser_user_agent

def main():
 from playwright.sync_api import sync_playwright
 request=json.load(sys.stdin);validate_url(request['url']);deadline=time.monotonic()+19
 def remaining():return max(1,int((deadline-time.monotonic())*1000))
 with sync_playwright() as driver:
  browser=driver.chromium.launch(**browser_options(),headless=True,chromium_sandbox=True,timeout=min(8000,remaining()))
  try:
   context=browser.new_context(viewport=dict(width=1024,height=768),service_workers='block',accept_downloads=False)
   context.route_web_socket('**/*', lambda ws: ws.close())
   page=context.new_page();requests=[0];navigation=[0];publishers=[]
   context.set_extra_http_headers({'User-Agent':browser_user_agent(page.evaluate('navigator.userAgent'))})
   def route(r):
    requests[0]+=1
    try:validate_url(r.request.url)
    except ValueError:r.abort();return
    if r.request.is_navigation_request() and r.request.frame==page.main_frame:
     navigation[0]+=1
     if request.get('newsStory') and urlsplit(r.request.url).hostname not in {'news.google.com','consent.google.com'}:publishers.append(r.request.url)
     if navigation[0]>REDIRECTS+1:r.abort();return
    if r.request.resource_type in {'image','font','media'} or requests[0]>100:r.abort()
    else:r.continue_()
   context.route('**/*',route)
   response=page.goto(request['url'],wait_until='commit',timeout=min(10000,remaining()))
   if response and response.status>=400:raise ValueError('Browser reader returned HTTP '+str(response.status))
   if request.get('newsStory'):
    try:page.wait_for_url(lambda u:urlsplit(u).hostname not in {'news.google.com','consent.google.com'},wait_until='domcontentloaded',timeout=min(12000,remaining()))
    except Exception:
     if urlsplit(page.url).hostname in {'news.google.com','consent.google.com'}:
      if publishers:
       sys.stdout.buffer.write(json.dumps(dict(url=publishers[-1],html='',needsFetch=True)).encode('utf-8'));return
      raise ValueError('Google News did not reveal the publisher. Open the story in the PC browser or retry.')
    try:page.wait_for_load_state('domcontentloaded',timeout=min(5000,remaining()))
    except Exception:pass
   else:
    try:page.wait_for_load_state('domcontentloaded',timeout=min(5000,remaining()))
    except Exception:pass
    # Give delayed applications time to replace an empty loading shell.
    try:
     page.wait_for_function("""() => {
       const body = document.body;
       if (!body) return false;
       const text = body.innerText.trim().toLowerCase();
       return (text && !['loading', 'loading...', 'loading\u2026'].includes(text))
           || body.querySelector('form, a[href], img[src]');
     }""", timeout=min(3500,remaining()))
    except Exception:pass
    page.wait_for_timeout(min(350,remaining()))
   validate_url(page.url)
   title=page.title().lower()
   blocked=any(x in title for x in ('unusual traffic','just a moment','before you continue')) or (urlsplit(page.url).hostname in {'google.com','www.google.com'} and urlsplit(page.url).path.startswith('/sorry/'))
   html=page.content()
   if len(html.encode())>HELPER_DOCUMENT_BYTES:raise ValueError('Rendered HTML exceeds helper input limit')
   sys.stdout.buffer.write(json.dumps(dict(url=page.url,html=html,blocked=blocked),ensure_ascii=False).encode('utf-8'))
  finally:browser.close()
if __name__=='__main__':
 try:main()
 except Exception as exc:print(str(exc),file=sys.stderr);raise SystemExit(1)
