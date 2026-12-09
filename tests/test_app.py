"""Selenium functional tests for the Notes web application."""
import os
import uuid

import pytest
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

APP_URL = os.environ.get("APP_URL", "http://localhost:5000")


@pytest.fixture
def driver():
    options = Options()
    options.binary_location = "/usr/bin/chromium"
    for arg in ("--headless=new", "--no-sandbox",
                "--disable-dev-shm-usage", "--window-size=1280,800"):
        options.add_argument(arg)
    drv = webdriver.Chrome(service=Service("/usr/bin/chromedriver"),
                           options=options)
    drv.implicitly_wait(5)
    yield drv
    drv.quit()


def test_home_page_loads(driver):
    """TC1: Home page opens and shows the title, heading and input form."""
    driver.get(APP_URL)
    assert "Wrong Title" in driver.title
    assert driver.find_element(By.TAG_NAME, "h1").text == "Notes App"
    assert driver.find_element(By.ID, "note-input").is_displayed()
    assert driver.find_element(By.ID, "add-button").is_displayed()


def test_add_note_is_saved_in_database(driver):
    """TC2: A new note is stored in MySQL and still shown after reload."""
    note = f"Selenium note {uuid.uuid4().hex[:8]}"
    driver.get(APP_URL)
    driver.find_element(By.ID, "note-input").send_keys(note)
    driver.find_element(By.ID, "add-button").click()

    WebDriverWait(driver, 10).until(
        EC.text_to_be_present_in_element((By.ID, "notes-list"), note))

    # Reload the page: the note must come back from the database
    driver.get(APP_URL)
    items = [el.text for el in
             driver.find_elements(By.CSS_SELECTOR, "#notes-list .note-item")]
    assert note in items


def test_health_endpoint_reports_database_connected(driver):
    """TC3: /health confirms the app container can reach the DB container."""
    driver.get(APP_URL + "/health")
    body = driver.find_element(By.TAG_NAME, "body").text
    assert "connected" in body
    assert "ok" in body
