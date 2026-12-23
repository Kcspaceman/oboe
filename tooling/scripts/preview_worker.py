"""Private bounded browser worker; stdout is the shared OBI2 bitmap format."""
import io
import json
from pathlib import Path
import sys
import time

from network_policy import browser_options
from fetch_document import image_bytes, validate_url
from oboe_limits import PREVIEW_SECONDS, REDIRECTS
from helper_user_agent import browser_user_agent


def main():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as driver:
        if '--check' in sys.argv:
            if not Path(driver.chromium.executable_path).exists():
                raise ValueError('Chromium is not installed. Run: python -m playwright install chromium')
            return
        request = json.load(sys.stdin)
        validate_url(request['url'])
        width, height = request['width'], request['height']
        deadline = time.monotonic() + PREVIEW_SECONDS - 2
        def remaining():
            return max(1, int((deadline-time.monotonic())*1000))
        browser = driver.chromium.launch(**browser_options(),headless=True,chromium_sandbox=True, timeout=min(10000, remaining()))
        budget_error = []
        try:
            context = browser.new_context(viewport=dict(width=width*4, height=height*4),
                                          device_scale_factor=1, accept_downloads=False,
                                          service_workers='block')
            context.route_web_socket('**/*', lambda ws: ws.close())
            page = context.new_page()
            context.set_extra_http_headers({'User-Agent':browser_user_agent(page.evaluate('navigator.userAgent'))})
            count = 0
            def observe(req):
                nonlocal count
                count += 1
                previous = req.redirected_from
                hops = 0
                while previous is not None:
                    hops += 1
                    previous = previous.redirected_from
                if count > 80 or (req.is_navigation_request() and req.frame == page.main_frame and hops > REDIRECTS):
                    # Block excess resources without destroying a usable main page.
                    if hops > REDIRECTS:
                        budget_error.append('Preview redirect limit exceeded')
                        page.close()
            page.on('request', observe)
            def route_request(route):
                req = route.request
                if count > 80 and not req.is_navigation_request():
                    route.abort(); return
                if budget_error and req.is_navigation_request():
                    route.abort(); return
                if req.resource_type in {'media', 'font'}:
                    route.abort()
                    return
                try:
                    validate_url(req.url)
                    route.continue_()
                except ValueError:
                    route.abort()
            context.route('**/*', route_request)
            try:
                response = page.goto(request['url'], wait_until='commit', timeout=min(10000,remaining()))
                try: page.wait_for_load_state('domcontentloaded',timeout=min(4000,remaining()))
                except Exception: pass  # Capture a usable partial page within the budget.
            except Exception:
                if budget_error:
                    raise ValueError(budget_error[0])
                raise
            if response is None or response.status >= 400:
                raise ValueError('Preview page returned HTTP '+str(response.status if response else 'error'))
            # A bounded settling window; evaluate(requestAnimationFrame) can hang or
            # lose its execution context on live-site navigation.
            page.wait_for_timeout(min(350, remaining()))
            png = page.screenshot(type='png', full_page=False, animations='disabled', timeout=remaining())
            sys.stdout.buffer.write(image_bytes(png, width, height, preview=True))
        except Exception:
            # Redirect callbacks can close the page during the settling window,
            # after goto already returned. Preserve the useful cause in every stage.
            if budget_error:
                raise ValueError(budget_error[0])
            raise
        finally:
            browser.close()


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(1)
