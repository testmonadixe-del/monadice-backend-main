import os
from playwright.sync_api import sync_playwright
import uuid

TEMPLATE_PATH = "app/templates/banner.html"

def generate_html_banner(title: str):
    # Load template
    with open(TEMPLATE_PATH, "r") as f:
        html = f.read()

    # Replace the placeholder
    html = html.replace("{{TITLE}}", title)

    # Output filename
    file_name = f"banner_{uuid.uuid4().hex}.png"
    output_path = f"/tmp/{file_name}"

    # Render with Playwright
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1920, "height": 1080})
        page.set_content(html, wait_until="networkidle")
        
        # Add slight delay to ensure CSS animations load properly
        page.wait_for_timeout(300)
        
        page.screenshot(path=output_path)
        browser.close()

    return output_path   # Return local PNG path