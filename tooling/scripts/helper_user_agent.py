"""Accurate transport identities; no Newton or fixed Chrome impersonation."""
import platform
import sys
from helper_state import VERSION

PRODUCT='OboeHelper/'+VERSION

def http_user_agent():
    return f'{PRODUCT} (Python-urllib/{sys.version_info.major}.{sys.version_info.minor}; {platform.system()})'

def browser_user_agent(actual):
    # Supplied by navigator.userAgent in the running browser, including its
    # actual platform/version/headless marker. Keep normal compatibility tokens.
    return actual+' '+PRODUCT if PRODUCT not in actual.split() else actual
