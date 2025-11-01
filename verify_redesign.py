from playwright.sync_api import sync_playwright, expect

def run():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        page.goto("http://localhost:5001")

        # Log in
        page.get_by_label("Username").fill("testuser")
        page.get_by_label("Password").fill("password")
        page.get_by_role("button", name="Sign In").click()

        # Wait for dashboard to load and take screenshot
        expect(page).to_have_url("http://localhost:5001/dashboard")
        page.screenshot(path="verification.png")

        browser.close()

if __name__ == "__main__":
    run()
