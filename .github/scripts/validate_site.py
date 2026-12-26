#!/usr/bin/env python3
"""Static integrity checks for the OVERSTRIKES GitHub Pages site."""
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit
import sys
import re

ROOT = Path(__file__).resolve().parents[2]
PAGES = [
    Path("index.html"),
    Path("admin/index.html"),
    Path("admin/manage.html"),
    Path("auth-callback.html"),
]

class PageParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.ids = set()
        self.duplicates = set()
        self.refs = []
        self.images_without_alt = 0
        self.external_blank_without_rel = 0
        self.meta_description = False
        self.canonical = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        element_id = attrs.get("id")
        if element_id:
            if element_id in self.ids:
                self.duplicates.add(element_id)
            self.ids.add(element_id)

        if tag == "img" and "alt" not in attrs:
            self.images_without_alt += 1

        for attr in ("href", "src"):
            value = attrs.get(attr, "").strip()
            if value:
                self.refs.append((tag, attr, value))

        if tag == "a" and attrs.get("target") == "_blank":
            rel = set(attrs.get("rel", "").lower().split())
            if not {"noopener", "noreferrer"}.intersection(rel):
                self.external_blank_without_rel += 1

        if tag == "meta" and attrs.get("name", "").lower() == "description":
            self.meta_description = bool(attrs.get("content", "").strip())
        if tag == "link" and attrs.get("rel", "").lower() == "canonical":
            self.canonical = bool(attrs.get("href", "").strip())


def resolve_local_reference(page, value):
    parsed = urlsplit(value)
    if parsed.scheme or parsed.netloc or value.startswith(("data:", "javascript:", "mailto:", "tel:")):
        return None
    path = parsed.path
    if not path:
        return None
    if path.startswith("/"):
        candidate = ROOT / path.lstrip("/")
    else:
        candidate = (ROOT / page.parent / path).resolve()
    if candidate.is_dir():
        candidate = candidate / "index.html"
    return candidate


errors = []
checked = 0
for relative in PAGES:
    page_path = ROOT / relative
    if not page_path.is_file():
        errors.append(f"Missing required page: {relative}")
        continue

    parser = PageParser()
    parser.feed(page_path.read_text(encoding="utf-8"))
    checked += 1

    if parser.duplicates:
        errors.append(f"{relative}: duplicate HTML id(s): {', '.join(sorted(parser.duplicates))}")
    if parser.images_without_alt:
        errors.append(f"{relative}: {parser.images_without_alt} image(s) missing alt attributes")
    if parser.external_blank_without_rel:
        errors.append(f"{relative}: {parser.external_blank_without_rel} target=_blank link(s) missing noopener/noreferrer")

    for tag, attr, value in parser.refs:
        target = resolve_local_reference(relative, value)
        if target is not None and not target.is_file():
            errors.append(f"{relative}: broken local {attr} reference '{value}'")

if not (ROOT / "robots.txt").is_file():
    errors.append("Missing robots.txt")
if not (ROOT / "sitemap.xml").is_file():
    errors.append("Missing sitemap.xml")

home = PageParser()
home.feed((ROOT / "index.html").read_text(encoding="utf-8"))
if not home.meta_description:
    errors.append("index.html: missing meta description")
if not home.canonical:
    errors.append("index.html: missing canonical URL")

admin_html = (ROOT / "admin/index.html").read_text(encoding="utf-8")
forgot_button_id_pos = admin_html.find('id="forgotPasswordButton"')
forgot_button_open = admin_html.rfind("<button", 0, forgot_button_id_pos) if forgot_button_id_pos >= 0 else -1
forgot_button_end = admin_html.find("</button>", forgot_button_id_pos) if forgot_button_id_pos >= 0 else -1
forgot_button_markup = admin_html[forgot_button_open:forgot_button_end + len("</button>")] if forgot_button_open >= 0 and forgot_button_end >= 0 else ""
button_text = forgot_button_markup.lower()
if not forgot_button_markup or not (
    "forgot password?" in button_text or "loading recovery service" in button_text
):
    errors.append("admin/index.html: missing Forgot password recovery control")
elif "forgot password?" not in admin_html.lower():
    errors.append("admin/index.html: missing enabled Forgot password button label in recovery initialization")
else:
    login_form_end = admin_html.find("</form>", admin_html.find('id="loginForm"'))
    if login_form_end < 0 or forgot_button_open < login_form_end:
        errors.append("admin/index.html: Forgot password button must be outside the required login form")
if '#forgotPasswordButton{display:block' not in admin_html.replace(" ", ""):
    errors.append("admin/index.html: Forgot password button must have an explicit visible display rule")
if "resetPasswordForEmail" not in admin_html:
    errors.append("admin/index.html: missing Supabase password recovery request handler")
if "Recovery unavailable" not in admin_html or "Loading recovery service" not in admin_html:
    errors.append("admin/index.html: missing recovery-service loading/error feedback")

callback_html = (ROOT / "auth-callback.html").read_text(encoding="utf-8")
for required in ("token_hash", "verifyOtp", 'type: "recovery"', "updateUser"):
    if required not in callback_html:
        errors.append(f"auth-callback.html: missing password recovery step '{required}'")

if errors:
    print("OVERSTRIKES static integrity validation FAILED:")
    for error in errors:
        print(f" - {error}")
    sys.exit(1)

print(f"OVERSTRIKES static integrity validation passed ({checked} HTML pages checked).")
