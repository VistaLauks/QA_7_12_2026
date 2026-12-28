import time
import pytest
import allure
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager


# ============================================================
# 1. ХУК ДЛЯ СКРИНШОТОВ ПРИ ПАДЕНИИ ТЕСТА
# ============================================================

@pytest.hookimpl(tryfirst=True, hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    rep = outcome.get_result()
    setattr(item, f"rep_{rep.when}", rep)


# ============================================================
# 2. ФИКСТУРЫ
# ============================================================

@pytest.fixture(scope="function")
def driver(request):
    """Фикстура: запуск и закрытие браузера (режим инкогнито) + скриншот при ошибке"""
    with allure.step("Запуск браузера Chrome в режиме инкогнито"):
        options = Options()
        options.add_argument("--incognito")

        service = Service(ChromeDriverManager().install())
        driver = webdriver.Chrome(service=service, options=options)
        driver.maximize_window()
        driver.get("https://www.saucedemo.com/")

    yield driver

    # Если тест упал на этапе выполнения (call) — прикрепляем скриншот в Allure
    if hasattr(request.node, "rep_call") and request.node.rep_call.failed:
        allure.attach(
            driver.get_screenshot_as_png(),
            name=f"Screenshot_{request.node.name}",
            attachment_type=allure.attachment_type.PNG
        )

    with allure.step("Закрытие браузера"):
        driver.quit()


@pytest.fixture
def logged_in_driver(driver):
    """Фикстура: авторизованный пользователь"""
    with allure.step("Авторизация пользователем error_user"):
        driver.find_element(By.ID, "user-name").send_keys("standard_user")
        driver.find_element(By.ID, "password").send_keys("secret_sauce")
        driver.find_element(By.ID, "login-button").click()
        WebDriverWait(driver, 10).until(EC.visibility_of_element_located((By.CLASS_NAME, "inventory_list")))
    return driver


# ============================================================
# 3. ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ (С ШАГАМИ ALLURE)
# ============================================================

@allure.step("Получение количества товаров в корзине")
def get_cart_badge_count(driver):
    """Возвращает количество товаров в корзине"""
    try:
        badge = WebDriverWait(driver, 3).until(
            EC.presence_of_element_located((By.CLASS_NAME, "shopping_cart_badge"))
        )
        return int(badge.text)
    except Exception:
        return 0


@allure.step("Открытие корзины")
def open_cart(driver):
    """Открывает корзину"""
    driver.find_element(By.CLASS_NAME, "shopping_cart_link").click()
    WebDriverWait(driver, 5).until(EC.visibility_of_element_located((By.CLASS_NAME, "cart_list")))
    time.sleep(0.5)


@allure.step("Удаление всех товаров из корзины")
def remove_all_items_from_cart(driver):
    """Удаляет все товары из корзины"""
    remove_buttons = driver.find_elements(By.CSS_SELECTOR, ".cart_button")
    for btn in remove_buttons:
        if "Remove" in btn.text:
            btn.click()
            time.sleep(0.3)


@allure.step("Предварительная очистка корзины перед тестом")
def clear_cart_before_test(driver):
    """Очищает корзину перед тестом"""
    badge = get_cart_badge_count(driver)
    if badge > 0:
        open_cart(driver)
        remove_all_items_from_cart(driver)
        driver.find_element(By.ID, "continue-shopping").click()
        WebDriverWait(driver, 5).until(EC.visibility_of_element_located((By.CLASS_NAME, "inventory_list")))
        time.sleep(0.5)


@allure.step("Заполнение формы оформления заказа: {first_name} {last_name}, индекс {zip_code}")
def fill_checkout_form(driver, first_name, last_name, zip_code):
    """Заполняет форму оформления заказа"""
    driver.find_element(By.ID, "first-name").send_keys(first_name)
    driver.find_element(By.ID, "last-name").send_keys(last_name)
    driver.find_element(By.ID, "postal-code").send_keys(zip_code)


# ============================================================
# 4. ТЕСТЫ
# ============================================================

# ---------- ТЕСТ 1: УСПЕШНАЯ ПОКУПКА ----------
@allure.feature("Оформление заказа")
@allure.story("Покупка товаров")
@allure.title("Успешное оформление заказа одним товаром")
@allure.severity(allure.severity_level.BLOCKER)
@pytest.mark.smoke
@pytest.mark.regression
def test_successful_purchase(logged_in_driver):
    driver = logged_in_driver
    clear_cart_before_test(driver)

    with allure.step("Добавление первого товара в корзину"):
        add_btn = driver.find_element(By.CLASS_NAME, "btn_inventory")
        add_btn.click()
        time.sleep(0.5)
        assert get_cart_badge_count(driver) == 1, "Счётчик корзины не равен 1"

    open_cart(driver)

    with allure.step("Проверка наличия добавленного товара в корзине"):
        cart_items = driver.find_elements(By.CLASS_NAME, "cart_item")
        assert len(cart_items) == 1, "В корзине должен быть ровно 1 товар"

    with allure.step("Переход к оформлению заказа (Checkout)"):
        driver.find_element(By.ID, "checkout").click()
        WebDriverWait(driver, 5).until(EC.url_contains("checkout-step-one"))

    fill_checkout_form(driver, "Иван", "Петров", "123456")

    with allure.step("Подтверждение данных и завершение покупки"):
        driver.find_element(By.ID, "continue").click()
        WebDriverWait(driver, 5).until(EC.url_contains("checkout-step-two"))
        driver.find_element(By.ID, "finish").click()

    with allure.step("Проверка сообщения об успешном заказе"):
        success_msg = WebDriverWait(driver, 10).until(
            EC.visibility_of_element_located((By.CLASS_NAME, "complete-header"))
        ).text
        assert success_msg == "Thank you for your order!", f"Неожиданное сообщение: {success_msg}"


# ---------- ТЕСТ 2: ОЧИЩЕНИЕ КОРЗИНЫ ----------
@allure.feature("Корзина")
@allure.story("Управление товарами в корзине")
@allure.title("Добавление нескольких товаров и полная очистка корзины")
@allure.severity(allure.severity_level.NORMAL)
@pytest.mark.regression
def test_clear_cart(logged_in_driver):
    driver = logged_in_driver
    clear_cart_before_test(driver)

    with allure.step("Добавление 3 товаров в корзину"):
        add_buttons = driver.find_elements(By.CLASS_NAME, "btn_inventory")
        count = 0
        for i in range(min(3, len(add_buttons))):
            add_buttons[i].click()
            count += 1
            time.sleep(0.5)
            WebDriverWait(driver, 5).until(
                lambda d: get_cart_badge_count(d) == count,
                f"Счётчик не обновился до {count}"
            )

    open_cart(driver)

    with allure.step("Проверка количества товаров в корзине перед удалением"):
        cart_items = driver.find_elements(By.CLASS_NAME, "cart_item")
        assert len(cart_items) == count

    remove_all_items_from_cart(driver)

    with allure.step("Проверка, что корзина пуста и бейдж исчез"):
        cart_items_after = driver.find_elements(By.CLASS_NAME, "cart_item")
        assert len(cart_items_after) == 0, "Корзина не очистилась"

        badges = driver.find_elements(By.CLASS_NAME, "shopping_cart_badge")
        assert len(badges) == 0, "Счётчик корзины должен исчезнуть"


# ---------- ТЕСТ 3: НЕУСПЕШНАЯ АВТОРИЗАЦИЯ ----------
@allure.feature("Авторизация")
@allure.story("Негативные сценарии входа")
@allure.title("Вход с неверным логином и паролем")
@allure.severity(allure.severity_level.CRITICAL)
@pytest.mark.smoke
@pytest.mark.regression
def test_unsuccessful_login(driver):
    with allure.step("Ввод невалидных учетных данных и нажатие Login"):
        driver.find_element(By.ID, "user-name").send_keys("invalid_user")
        driver.find_element(By.ID, "password").send_keys("invalid_pass")
        driver.find_element(By.ID, "login-button").click()

    with allure.step("Проверка текста ошибки авторизации"):
        error = WebDriverWait(driver, 10).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, "[data-test='error']"))
        )
        expected = "Epic sadface: Username and password do not match any user in this service"
        assert error.text == expected
        assert "saucedemo.com" in driver.current_url


# ---------- ТЕСТ 4: ВЫХОД ИЗ СИСТЕМЫ ----------
@allure.feature("Авторизация")
@allure.story("Выход из аккаунта")
@allure.title("Выход из системы через боковое меню (Logout)")
@allure.severity(allure.severity_level.NORMAL)
@pytest.mark.regression
def test_logout(logged_in_driver):
    driver = logged_in_driver

    with allure.step("Открытие бокового меню и клик по Logout"):
        driver.find_element(By.ID, "react-burger-menu-btn").click()
        time.sleep(0.5)

        logout_btn = driver.find_element(By.ID, "logout_sidebar_link")
        ActionChains(driver).move_to_element(logout_btn).click().perform()

    with allure.step("Проверка возврата на страницу логина"):
        username_field = WebDriverWait(driver, 10).until(
            EC.visibility_of_element_located((By.ID, "user-name"))
        )
        assert username_field.is_displayed()
        assert "inventory" not in driver.current_url


# ============================================================
# 5. ЗАПУСК
# ============================================================
if __name__ == "__main__":
    pytest.main(["-v", "--tb=short", "--alluredir=allure-results", __file__])
