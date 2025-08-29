#!/usr/bin/env python3
"""
FanTrax Cookie Capture Script

This script opens a Chrome browser window, navigates to the FanTrax login page,
and waits for you to log in manually. After logging in, it saves the session
cookies to a file for use with the FanTrax API.

Usage:
    python scripts/capture_fantrax_cookies.py

After running:
    1. A Chrome browser window will open
    2. Log in to your FanTrax account manually
    3. Wait for the script to save cookies
    4. Cookies will be saved to 'data/fantrax_cookies.pkl'
"""

import os
import pickle
import time
from pathlib import Path

try:
    from selenium import webdriver
    from selenium.webdriver.chrome.service import Service
    from selenium.webdriver.chrome.options import Options
    from webdriver_manager.chrome import ChromeDriverManager
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support.ui import WebDriverWait
    from selenium.webdriver.support import expected_conditions as EC
except ImportError as e:
    print(f"❌ Missing dependencies: {e}")
    print("💡 Install with: pip install selenium webdriver-manager")
    exit(1)


def capture_fantrax_cookies(wait_time: int = 60, headless: bool = False):
    """
    Capture FanTrax session cookies by automating browser login.
    
    Args:
        wait_time: How long to wait for manual login (seconds)
        headless: Whether to run browser in headless mode (not recommended)
    """
    print("🚀 FanTrax Cookie Capture")
    print("=" * 50)
    
    # Ensure data directory exists
    data_dir = Path("data")
    data_dir.mkdir(exist_ok=True)
    
    cookie_file = data_dir / "fantrax_cookies.pkl"
    
    # Set up Chrome WebDriver options
    service = Service(ChromeDriverManager().install())
    options = Options()
    
    if headless:
        options.add_argument("--headless")
    else:
        options.add_argument("--window-size=1920,1200")
    
    # Add realistic user agent
    options.add_argument(
        "user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/97.0.4692.71 Safari/537.36"
    )
    
    try:
        print("🌐 Opening Chrome browser...")
        with webdriver.Chrome(service=service, options=options) as driver:
            
            # Navigate to FanTrax login page
            print("📄 Navigating to FanTrax login page...")
            driver.get("https://www.fantrax.com/login")
            
            print(f"⏳ Please log in to your FanTrax account in the browser window.")
            print(f"   Waiting {wait_time} seconds for you to complete login...")
            print(f"   Once logged in, navigate to your league page to ensure session is active.")
            
            # Wait for manual login
            time.sleep(wait_time)
            
            # Check if we're logged in by looking for common post-login elements
            try:
                # Look for elements that indicate we're logged in
                WebDriverWait(driver, 5).until(
                    lambda d: "login" not in d.current_url.lower()
                )
                print("✅ Login detected (URL changed from login page)")
            except:
                print("⚠️  Still on login page - proceeding anyway to capture any available cookies")
            
            # Get all cookies
            cookies = driver.get_cookies()
            
            if not cookies:
                print("❌ No cookies found! Make sure you completed the login process.")
                return False
            
            # Save cookies to file
            print(f"💾 Saving {len(cookies)} cookies to {cookie_file}")
            with open(cookie_file, "wb") as f:
                pickle.dump(cookies, f)
            
            # Display saved cookies (names only for security)
            print("📋 Saved cookies:")
            for cookie in cookies:
                print(f"   - {cookie['name']} (domain: {cookie.get('domain', 'N/A')})")
            
            print(f"\n✅ Cookies saved successfully!")
            print(f"   File: {cookie_file.absolute()}")
            print(f"   You can now use the FanTrax API with authentication.")
            
            return True
            
    except Exception as e:
        print(f"❌ Error during cookie capture: {e}")
        return False


def verify_cookies():
    """Verify that cookies were saved and display basic info."""
    cookie_file = Path("data/fantrax_cookies.pkl")
    
    if not cookie_file.exists():
        print("❌ No cookie file found. Run capture first.")
        return False
    
    try:
        with open(cookie_file, "rb") as f:
            cookies = pickle.load(f)
        
        print(f"📋 Found {len(cookies)} cookies in {cookie_file}")
        
        # Look for important FanTrax cookies
        important_cookies = ['sessionToken', 'user', 'auth', 'login']
        found_important = []
        
        for cookie in cookies:
            if any(important in cookie['name'].lower() for important in important_cookies):
                found_important.append(cookie['name'])
        
        if found_important:
            print(f"🔑 Found authentication cookies: {found_important}")
        else:
            print("⚠️  No obvious authentication cookies found")
        
        return True
        
    except Exception as e:
        print(f"❌ Error reading cookies: {e}")
        return False


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Capture FanTrax session cookies")
    parser.add_argument("--wait", type=int, default=60, 
                       help="Time to wait for manual login (default: 60s)")
    parser.add_argument("--headless", action="store_true",
                       help="Run browser in headless mode (not recommended)")
    parser.add_argument("--verify", action="store_true",
                       help="Verify existing cookies instead of capturing new ones")
    
    args = parser.parse_args()
    
    if args.verify:
        verify_cookies()
    else:
        success = capture_fantrax_cookies(wait_time=args.wait, headless=args.headless)
        if success:
            print("\n🎯 Next steps:")
            print("   1. Test the FanTrax integration with: python scripts/test_api_connectivity.py")
            print("   2. Use the enhanced integration in your pipeline")
        else:
            print("\n💡 Troubleshooting:")
            print("   - Make sure you fully completed the login process")
            print("   - Try increasing wait time with --wait 120")
            print("   - Check that Chrome browser is installed")
