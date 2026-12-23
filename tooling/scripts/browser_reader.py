"""Render JavaScript-dependent reading routes in a bounded PC subprocess."""
import json,os,signal,subprocess,sys,threading
from pathlib import Path
_lock=threading.Lock()
class BrowserReadingError(ValueError):
 def __init__(self,message,url):super().__init__(message);self.final_url=url

def render_document(url, news_story=False):
 from fetch_document import validate_url
 validate_url(url)
 if not _lock.acquire(blocking=False):raise ValueError('Browser reader is busy. Retry shortly.')
 process=None
 try:
  options=dict(stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
  if os.name=='nt':options['creationflags']=subprocess.CREATE_NEW_PROCESS_GROUP|subprocess.CREATE_NO_WINDOW
  else:options['start_new_session']=True
  process=subprocess.Popen([sys.executable,str(Path(__file__).with_name('browser_reader_worker.py'))],**options)
  try:output,error=process.communicate(json.dumps(dict(url=url,newsStory=news_story)).encode(),timeout=22)
  except subprocess.TimeoutExpired:
   if os.name=='nt':subprocess.run(['taskkill','/PID',str(process.pid),'/T','/F'],capture_output=True,timeout=5,creationflags=subprocess.CREATE_NO_WINDOW)
   else:os.killpg(process.pid,signal.SIGKILL)
   process.kill();process.communicate(timeout=5)
   raise ValueError('Browser reader timed out. Retry this page.')
  if process.returncode:
   detail=error.decode(errors='replace')[-350:]
   if 'Executable doesn' in detail or 'No module named' in detail:detail='Browser reading needs Chromium. Run Enable Oboe Previews on the helper PC.'
   raise ValueError(detail or 'Browser reader unavailable. Enable Chromium in the helper.')
  if len(output)>5*1024*1024:raise ValueError('Rendered document exceeds helper limit')
  result=json.loads(output);validate_url(result['url'])
  if result.get('needsFetch'):
   # Chromium can reveal the normal navigation target even if its connection
   # fails before commit. Try the same public publisher URL with our HTTP client.
   from fetch_document import fetch_bytes,decode_document_body
   try:
    data,final,headers=fetch_bytes(result['url'],4*1024*1024,allow_partial=True,seconds=10)
    if headers.get_content_type() not in {'text/html','application/xhtml+xml'}:raise ValueError('Publisher did not return a readable HTML page.')
    return decode_document_body(data,headers).decode(headers.get_content_charset() or 'utf-8','replace'),final
   except (OSError,ValueError) as exc:raise BrowserReadingError('Publisher request failed: '+str(exc),result['url']) from exc
  if result.get('blocked'):raise BrowserReadingError('This site requires a PC browser confirmation before it can be read.',result['url'])
  return result['html'],result['url']
 finally:_lock.release()
