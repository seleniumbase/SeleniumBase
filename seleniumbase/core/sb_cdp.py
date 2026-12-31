"""The CDP Mode API (sync format), which wraps the async format."""
import asyncio
import fasteners
import mycdp
import os
import random
import re
import sys
import time
import traceback
from contextlib import suppress
from filelock import FileLock
from seleniumbase import config as sb_config
from seleniumbase.config import settings
from seleniumbase.fixtures import constants
from seleniumbase.fixtures import js_utils
from seleniumbase.fixtures import page_utils
from seleniumbase.fixtures import shared_utils
from seleniumbase.undetected.cdp_driver import cdp_util
from seleniumbase.undetected.cdp_driver import tab as cdp_tab


class CDPMethods():
    def __init__(self, loop, page, driver):
        self.loop = loop
        self.page = page
        self.driver = driver
        self.__initialize_variables()

    def __initialize_variables(self):
        self.__page_source_count = 0
        self.__screenshot_count = 0
        self.__saved_pdf_count = 0
        self.__logs_data_count = 0
        self.__last_data_file = None
        # Set variables that may be useful to developers
        self.log_path = constants.Logs.LATEST
        self.log_abspath = os.path.abspath(self.log_path)
        self.data_path = os.path.join(self.log_path, self.__get_script_id())
        self.data_abspath = os.path.abspath(self.data_path)

    def _swap_driver(self, driver):
        self.driver = driver
        self.page = driver.cdp.page
        self.loop = driver.cdp.loop

    def __is_using_fast_mode(self):
        if (
            (hasattr(sb_config, "fast_mode") and sb_config.fast_mode)
            or "--fast" in sys.argv
        ):
            return True
        return False

    def __slow_mode_pause_if_set(self):
        if (
            (hasattr(sb_config, "demo_mode") and sb_config.demo_mode)
            or "--demo" in sys.argv
        ):
            time.sleep(0.4)
        elif (
            (hasattr(sb_config, "slow_mode") and sb_config.slow_mode)
            or "--slow" in sys.argv
        ):
            time.sleep(0.2)

    def __add_light_pause(self):
        time.sleep(0.007)

    def __convert_to_css_if_xpath(self, selector):
        if page_utils.is_xpath_selector(selector):
            with suppress(Exception):
                css = js_utils.convert_to_css_selector(selector, "xpath")
                if css:
                    return css
        return selector

    def __add_sync_methods(self, element):
        if not element:
            return element
        element.clear_input = lambda: self.__clear_input(element)
        element.click = lambda: self.__click(element)
        element.flash = lambda *args, **kwargs: self.__flash(
            element, *args, **kwargs
        )
        element.focus = lambda: self.__focus(element)
        element.gui_click = (
            lambda *args, **kwargs: self.__gui_click(element, *args, **kwargs)
        )
        element.highlight_overlay = lambda: self.__highlight_overlay(element)
        element.is_in_viewport = lambda: self.__is_in_viewport(element)
        element.mouse_click = lambda: self.__mouse_click(element)
        element.click_with_offset = (
            lambda *args, **kwargs: self.__mouse_click_with_offset_async(
                element, *args, **kwargs
            )
        )
        element.click_and_hold = (
            lambda *args, **kwargs: (
                self.__mouse_click_and_hold(element, *args, **kwargs)
            )
        )
        element.mouse_drag = (
            lambda destination: self.__mouse_drag(element, destination)
        )
        element.mouse_move = lambda: self.__mouse_move(element)
        element.press_keys = lambda text: self.__press_keys(element, text)
        element.query_selector = (
            lambda selector: self.__query_selector(element, selector)
        )
        element.querySelector = element.query_selector
        element.query_selector_all = (
            lambda selector: self.__query_selector_all(element, selector)
        )
        element.querySelectorAll = element.query_selector_all
        element.remove_from_dom = lambda: self.__remove_from_dom(element)
        element.save_screenshot = (
            lambda *args, **kwargs: self.__save_screenshot(
                element, *args, **kwargs)
        )
        element.save_to_dom = lambda: self.__save_to_dom(element)
        element.scroll_into_view = lambda: self.__scroll_into_view(element)
        element.select_option = lambda: self.__select_option(element)
        element.send_file = (
            lambda *file_paths: self.__send_file(element, *file_paths)
        )
        element.send_keys = lambda text, **kwargs: self.__send_keys(
            element, text, **kwargs
        )
        element.set_text = lambda value: self.__set_text(element, value)
        element.set_value = lambda value: self.__set_value(element, value)
        element.type = lambda text: self.__type(element, text)
        element.get_position = lambda: self.__get_position(element)
        element.get_html = lambda: self.__get_html(element)
        element.get_js_attributes = lambda: self.__get_js_attributes(element)
        element.get_attribute = (
            lambda attribute: self.__get_attribute(element, attribute)
        )
        # element.get_parent() should come last
        element.get_parent = lambda: self.__get_parent(element)
        return element

    def get(self, url, **kwargs):
        url = shared_utils.fix_url_as_needed(url)
        driver = self.driver
        if hasattr(driver, "cdp_base"):
            driver = driver.cdp_base
        load_timeout = 60.0
        wait_timeout = 50.0
        if hasattr(sb_config, "_cdp_proxy") and sb_config._cdp_proxy:
            load_timeout = 90.0
            wait_timeout = 75.0
        try:
            task = self.page.get(url, **kwargs)
            self.loop.run_until_complete(
                asyncio.wait_for(task, timeout=load_timeout)
            )
        except asyncio.TimeoutError:
            print("Timeout loading %s" % url)
        except RuntimeError:
            self.loop.run_until_complete(
                self.page.get(url, **kwargs)
            )
        url_protocol = url.split(":")[0]
        safe_url = True
        if url_protocol not in ["about", "data", "chrome"]:
            safe_url = False
        if not safe_url and not self.__is_using_fast_mode():
            time.sleep(constants.UC.CDP_MODE_OPEN_WAIT)
            if shared_utils.is_windows():
                time.sleep(constants.UC.EXTRA_WINDOWS_WAIT)
        else:
            time.sleep(0.012)
        self.__slow_mode_pause_if_set()
        try:
            self.loop.run_until_complete(
                asyncio.wait_for(self.page.wait(), timeout=wait_timeout)
            )
        except asyncio.TimeoutError:
            pass
        except Exception:
            pass
        with suppress(Exception):
            # This section calls solve_captcha() automatically as needed
            page_title = self.loop.run_until_complete(self.page.get_title())
            if "..." in page_title or "…" in page_title:
                time.sleep(0.65)  # See if resolved automatically
                if shared_utils.is_linux():
                    time.sleep(0.222)  # Add wait time on Linux
                self.loop.run_until_complete(self.page.wait(0.15))
                page_title = self.loop.run_until_complete(
                    self.page.get_title()
                )
                if "..." in page_title or "…" in page_title:
                    self.loop.run_until_complete(self.page.wait(0.1))
                    if shared_utils.is_linux():
                        time.sleep(0.122)  # Add wait time on Linux
                    self.loop.run_until_complete(self.page.solve_captcha())
                    time.sleep(0.1)
                    self.loop.run_until_complete(self.page.wait(0.1))

    def activate_cdp_mode(self, url=None, **kwargs):
        """If calling this method from here, then it was likely done
        by accident because CDP Mode is already active at this point.
        If URL, then navigate there with any kwargs that were passed.
        If no URL (but kwargs are included) then refresh with kwargs.
        If no URL and no kwargs either, then do nothing."""
        if url:
            self.get(url, **kwargs)
        elif kwargs:
            self.get(self.get_current_url(), **kwargs)

    def open(self, url, **kwargs):
        self.get(url, **kwargs)

    def goto(self, url, **kwargs):
        self.get(url, **kwargs)

    def reload(self, ignore_cache=False, script_to_evaluate_on_load=None):
        self.loop.run_until_complete(
            self.page.reload(
                ignore_cache=ignore_cache,
                script_to_evaluate_on_load=script_to_evaluate_on_load,
            )
        )

    def refresh(self, *args, **kwargs):
        self.reload(*args, **kwargs)

    def goto_if_not_url(self, url):
        """Opens the url in the browser if it's not the current url (*).
        Parameters tagged on by search engines are ignored for this method.
        Eg. If the current url is:
            * https://www.bing.com/search?q=SeleniumBase&source=hp
            And the url privided by this method call is:
            * https://www.bing.com/search?q=SeleniumBase
            Then the urls will be considered the same,
            and no open() action will be performed.
        This method is primarily used by Recorder Mode script generation,
        where both clicks and opens are recorded. So if a click() action
        leads to an goto() action, then the script generator will attempt
        to convert the goto() action into goto_if_not_url() so that the
        same page isn't opened again if the user is already on the page."""
        current_url = self.get_current_url()
        if current_url != url:
            if (
                "?q=" not in current_url
                or "&" not in current_url
                or current_url.find("?q=") >= current_url.find("&")
                or current_url.split("&")[0] != url
            ):
                self.goto(url)

    def get_event_loop(self):
        return self.loop

    def get_rd_host(self):
        """Returns the remote-debugging host (likely 127.0.0.1)"""
        driver = self.driver
        if hasattr(driver, "cdp_base"):
            driver = driver.cdp_base
        return driver.config.host

    def get_rd_port(self):
        """Returns the remote-debugging port (commonly 9222)"""
        driver = self.driver
        if hasattr(driver, "cdp_base"):
            driver = driver.cdp_base
        return driver.config.port

    def get_rd_url(self):
        """Returns the remote-debugging URL, which is used for
        allowing the Playwright integration to launch stealthy,
        and also applies nest-asyncio for nested event loops so
        that SeleniumBase methods can be called from Playwright
        without encountering event loop error messages such as:
        Cannot run the event loop while another loop is running.
        Also fixes a NodeJS compatibility issue on old versions
        of macOS when using Playwright versions 1.65.0 or newer.
        Also sets an environment variable to hide this warning:
        Deprecation: "url.parse() behavior is not standardized".
        (github.com/microsoft/playwright-python/issues/3016)"""
        from seleniumbase.core import nest_asyncio
        nest_asyncio.apply()
        os.environ["NODE_NO_WARNINGS"] = "1"
        shared_utils.fix_playwright_node_compatibility()
        driver = self.driver
        if hasattr(driver, "cdp_base"):
            driver = driver.cdp_base
        host = driver.config.host
        port = driver.config.port
        return f"http://{host}:{port}"

    def get_endpoint_url(self):
        """Same as get_rd_url(), which returns the remote-debugging URL."""
        return self.get_rd_url()

    def get_port(self):
        """Same as get_rd_port(), which returns the remote-debugging port."""
        return self.get_rd_port()

    def get_websocket_url(self):
        """Returns the websocket URL of the active tab.
        The websocket URL starts with `ws://`."""
        return self.get_active_tab().websocket_url

    def add_handler(self, event, handler):
        self.page.add_handler(event, handler)

    def find_element(self, selector, best_match=False, timeout=None):
        """Similar to select(), but also finds elements by text content.
        When using text-based searches, if best_match=False, then will
        find the first element with the text. If best_match=True, then
        if multiple elements have that text, then will use the element
        with the closest text-length to the text being searched for."""
        if not timeout:
            timeout = settings.SMALL_TIMEOUT
        self.__add_light_pause()
        selector = self.__convert_to_css_if_xpath(selector)
        early_failure = False
        if (":contains(") in selector:
            selector, _ = page_utils.recalculate_selector(
                selector, by="css selector", xp_ok=True
            )
        failure = False
        try:
            if early_failure:
                raise Exception("Failed!")
            if (
                "contains(" not in selector
                and not page_utils.is_xpath_selector(selector)
                and not re.findall(r"\.\s", selector)
                and not re.findall(r"\.$", selector)
                and not re.findall(r"#\s", selector)
                and not re.findall(r"#$", selector)
                and (
                    selector in ["html", "body"]
                    or "[" in selector
                    or re.findall(r"\.\S", selector)
                    or re.findall(r"#\S", selector)
                    or " > " in selector
                )
            ):
                element = self.loop.run_until_complete(
                    self.page.select(selector, timeout=timeout)
                )
            else:
                element = self.loop.run_until_complete(
                    self.page.find(
                        selector, best_match=best_match, timeout=timeout
                    )
                )
        except Exception:
            failure = True
            plural = "s"
            if timeout == 1:
                plural = ""
            message = "\n Element {%s} was not found after %s second%s!" % (
                selector,
                timeout,
                plural,
            )
        if failure:
            raise Exception(message)
        element = self.__add_sync_methods(element)
        self.__slow_mode_pause_if_set()
        return element

    def find_element_by_text(self, text, tag_name=None, timeout=None):
        """Returns an element by matching text.
        Optionally, provide a tag_name to narrow down the search to an
        element with the given tag. (Eg: a, button, div, script, span)"""
        if not timeout:
            timeout = settings.SMALL_TIMEOUT
        if tag_name:
            try:
                return self.find_element(
                    '%s:contains("%s")' % (tag_name, text), timeout=timeout
                )
            except Exception:
                pass  # The exception will be raised later
        else:
            self.__add_light_pause()
            self.assert_text(text, timeout=timeout)
            elements = self.loop.run_until_complete(
                self.page.find_elements_by_text(text=text)
            )
            for element in elements:
                if element:
                    element = self.__add_sync_methods(element)
                    return self.__add_sync_methods(element)
        plural = "s"
        if timeout == 1:
            plural = ""
        raise Exception(
            "Text {%s} with tag {%s} was not found after %s second%s!"
            % (text, tag_name, timeout, plural)
        )

    def find_all(self, selector, timeout=None):
        if not timeout:
            timeout = settings.SMALL_TIMEOUT
        self.__add_light_pause()
        selector = self.__convert_to_css_if_xpath(selector)
        elements = self.loop.run_until_complete(
            self.page.find_all(selector, timeout=timeout)
        )
        updated_elements = []
        for element in elements:
            element = self.__add_sync_methods(element)
            updated_elements.append(element)
        return updated_elements

    def find_elements_by_text(self, text, tag_name=None):
        """Returns a list of elements by matching text.
        Optionally, provide a tag_name to narrow down the search to only
        elements with the given tag. (Eg: a, button, div, script, span)"""
        self.__add_light_pause()
        elements = self.loop.run_until_complete(
            self.page.find_elements_by_text(text=text)
        )
        updated_elements = []
        if tag_name:
            tag_name = tag_name.lower().strip()
        for element in elements:
            if element and not tag_name:
                element = self.__add_sync_methods(element)
                if element not in updated_elements:
                    updated_elements.append(element)
            elif (
                element
                and tag_name in element.tag_name.lower()
                and text.strip() in element.text
            ):
                element = self.__add_sync_methods(element)
                if element not in updated_elements:
                    updated_elements.append(element)
            elif (
                element
                and element.parent
                and tag_name in element.parent.tag_name.lower()
                and text.strip() in element.parent.text
            ):
                element = self.__add_sync_methods(element.parent)
                if element not in updated_elements:
                    updated_elements.append(element)
            elif (
                element
                and element.parent
                and element.parent.parent
                and tag_name in element.parent.parent.tag_name.lower()
                and text.strip() in element.parent.parent.text
            ):
                element = self.__add_sync_methods(element.parent.parent)
                if element not in updated_elements:
                    updated_elements.append(element)
        return updated_elements

    def select(self, selector, timeout=None):
        """Similar to find_element()."""
        if not timeout:
            timeout = settings.SMALL_TIMEOUT
        self.__add_light_pause()
        selector = self.__convert_to_css_if_xpath(selector)
        if (":contains(" in selector):
            return self.find_element(selector, timeout=timeout)
        failure = False
        message = ""
        try:
            element = self.loop.run_until_complete(
                self.page.select(selector, timeout=timeout)
            )
        except Exception:
            failure = True
            plural = "s"
            if timeout == 1:
                plural = ""
            msg = "\n Element {%s} was not found after %s second%s!"
            message = msg % (selector, timeout, plural)
        if failure:
            raise Exception(message)
        element = self.__add_sync_methods(element)
        self.__slow_mode_pause_if_set()
        return element

    def select_all(self, selector, timeout=None):
        if not timeout:
            timeout = settings.MINI_TIMEOUT
        self.__add_light_pause()
        selector = self.__convert_to_css_if_xpath(selector)
        if not self.is_element_present(selector):
            time.sleep(1)
            timeout = timeout - 1
            if timeout < 1:
                timeout = 1
            try:
                self.select(selector, timeout=timeout)
            except Exception:
                return []
        elements = self.loop.run_until_complete(
            self.page.select_all(selector, timeout=0.1)
        )
        updated_elements = []
        for element in elements:
            element = self.__add_sync_methods(element)
            updated_elements.append(element)
        return updated_elements

    def find_elements(self, selector, timeout=None):
        if not timeout:
            timeout = settings.MINI_TIMEOUT
        return self.select_all(selector, timeout=timeout)

    def find_visible_elements(self, selector, timeout=None):
        if not timeout:
            timeout = settings.MINI_TIMEOUT
        visible_elements = []
        elements = self.select_all(selector, timeout=timeout)
        for element in elements:
            with suppress(Exception):
                position = element.get_position()
                if (position.width != 0 or position.height != 0):
                    visible_elements.append(element)
        return visible_elements

    def click_nth_element(self, selector, number, scroll=True):
        elements = self.select_all(selector)
        if len(elements) < number:
            raise Exception(
                "Not enough matching {%s} elements to "
                "click number %s!" % (selector, number)
            )
        number = number - 1
        if number < 0:
            number = 0
        element = elements[number]
        if scroll:
            element.scroll_into_view()
        try:
            element.mouse_click()  # Simulated click (NO PyAutoGUI)
        except Exception:
            element.click()  # Standard CDP click (Can be detected)

    def click_nth_visible_element(self, selector, number, scroll=True):
        """Finds all matching page elements and clicks the nth visible one.
        Example: self.click_nth_visible_element('[type="checkbox"]', 5)
                (Clicks the 5th visible checkbox on the page.)"""
        elements = self.find_visible_elements(selector)
        if len(elements) < number:
            raise Exception(
                "Not enough matching {%s} elements to "
                "click number %s!" % (selector, number)
            )
        number = number - 1
        if number < 0:
            number = 0
        element = elements[number]
        if scroll:
            element.scroll_into_view()
        try:
            element.mouse_click()  # Simulated click (NO PyAutoGUI)
        except Exception:
            element.click()  # Standard CDP click (Can be detected)

    def click_link(self, link_text):
        self.find_elements_by_text(link_text, "a")[0].click()

    def go_back(self):
        self.loop.run_until_complete(self.page.back())

    def go_forward(self):
        self.loop.run_until_complete(self.page.forward())

    def get_navigation_history(self):
        return self.loop.run_until_complete(self.page.get_navigation_history())

    def __clear_input(self, element):
        return (
            self.loop.run_until_complete(element.clear_input_async())
        )

    def __click(self, element):
        result = (
            self.loop.run_until_complete(element.click_async())
        )
        if not self.__is_using_fast_mode():
            self.loop.run_until_complete(self.page.wait(0.2))
        return result

    def __flash(self, element, *args, **kwargs):
        element.scroll_into_view()
        if len(args) < 3 and "x_offset" not in kwargs:
            x_offset = self.__get_x_scroll_offset()
            kwargs["x_offset"] = x_offset
        if len(args) < 3 and "y_offset" not in kwargs:
            y_offset = self.__get_y_scroll_offset()
            kwargs["y_offset"] = y_offset
        return (
            self.loop.run_until_complete(
                element.flash_async(*args, **kwargs)
            )
        )

    def __focus(self, element):
        return (
            self.loop.run_until_complete(element.focus_async())
        )

    def __gui_click(self, element, timeframe=None):
        element.scroll_into_view()
        self.__add_light_pause()
        position = element.get_position()
        x = position.x
        y = position.y
        e_width = position.width
        e_height = position.height
        # Relative to window
        element_rect = {"height": e_height, "width": e_width, "x": x, "y": y}
        window_rect = self.get_window_rect()
        w_bottom_y = window_rect["y"] + window_rect["height"]
        viewport_height = window_rect["innerHeight"]
        x = window_rect["x"] + element_rect["x"]
        y = w_bottom_y - viewport_height + element_rect["y"]
        y_scroll_offset = window_rect["pageYOffset"]
        y = y - y_scroll_offset
        x = x + window_rect["scrollX"]
        y = y + window_rect["scrollY"]
        # Relative to screen
        element_rect = {"height": e_height, "width": e_width, "x": x, "y": y}
        e_width = element_rect["width"]
        e_height = element_rect["height"]
        e_x = element_rect["x"]
        e_y = element_rect["y"]
        x, y = ((e_x + e_width / 2.0) + 0.5), ((e_y + e_height / 2.0) + 0.5)
        if not timeframe or not isinstance(timeframe, (int, float)):
            timeframe = 0.25
        if timeframe > 3:
            timeframe = 3
        self.gui_click_x_y(x, y, timeframe=timeframe)
        if not self.__is_using_fast_mode():
            self.loop.run_until_complete(self.page.wait(0.2))
        return True

    def __highlight_overlay(self, element):
        return (
            self.loop.run_until_complete(element.highlight_overlay_async())
        )

    def __is_in_viewport(self, element):
        return (
            self.loop.run_until_complete(element.is_in_viewport_async())
        )

    def __mouse_click(self, element, timeframe=0):
        result = (
            self.loop.run_until_complete(
                element.mouse_click_async(timeframe=timeframe)
            )
        )
        if not self.__is_using_fast_mode():
            self.loop.run_until_complete(self.page.wait(0.2))
        return result

    def __mouse_click_and_hold(self, element, timeframe=2):
        result = (
            self.loop.run_until_complete(
                element.mouse_click_async(timeframe=timeframe)
            )
        )
        if not self.__is_using_fast_mode():
            self.loop.run_until_complete(self.page.wait(0.2))
        return result

    def __mouse_click_with_offset_async(self, element, *args, **kwargs):
        result = (
            self.loop.run_until_complete(
                element.mouse_click_with_offset_async(*args, **kwargs)
            )
        )
        if not self.__is_using_fast_mode():
            self.loop.run_until_complete(self.page.wait(0.2))
        return result

    def __mouse_drag(self, element, destination):
        return (
            self.loop.run_until_complete(element.mouse_drag_async(destination))
        )

    def __mouse_move(self, element):
        return (
            self.loop.run_until_complete(element.mouse_move_async())
        )

    def __press_keys(self, element, text):
        element.scroll_into_view()
        submit = False
        if text.endswith("\n") or text.endswith("\r"):
            submit = True
            text = text[:-1]
        for key in text:
            element.send_keys(key)
            time.sleep(float(0.0422 + (random.random() / 112.0)))
        if submit:
            element.send_keys("\r\n")
            time.sleep(0.044)
        self.__slow_mode_pause_if_set()
        return self.loop.run_until_complete(self.page.sleep(0.025))

    def __query_selector(self, element, selector):
        selector = self.__convert_to_css_if_xpath(selector)
        element2 = self.loop.run_until_complete(
            element.query_selector_async(selector)
        )
        element2 = self.__add_sync_methods(element2)
        return element2

    def __query_selector_all(self, element, selector):
        selector = self.__convert_to_css_if_xpath(selector)
        elements = self.loop.run_until_complete(
            element.query_selector_all_async(selector)
        )
        updated_elements = []
        for element in elements:
            element = self.__add_sync_methods(element)
            updated_elements.append(element)
        self.__slow_mode_pause_if_set()
        return updated_elements

    def __remove_from_dom(self, element):
        return (
            self.loop.run_until_complete(element.remove_from_dom_async())
        )

    def __save_screenshot(self, element, *args, **kwargs):
        return (
            self.loop.run_until_complete(
                element.save_screenshot_async(*args, **kwargs)
            )
        )

    def __save_to_dom(self, element):
        return (
            self.loop.run_until_complete(element.save_to_dom_async())
        )

    def __scroll_into_view(self, element):
        self.loop.run_until_complete(element.scroll_into_view_async())
        self.__add_light_pause()
        return None

    def __select_option(self, element):
        return (
            self.loop.run_until_complete(element.select_option_async())
        )

    def __send_file(self, element, *file_paths):
        return (
            self.loop.run_until_complete(element.send_file_async(*file_paths))
        )

    def __send_keys(self, element, text, **kwargs):
        return (
            self.loop.run_until_complete(
                element.send_keys_async(text, **kwargs)
            )
        )

    def __set_text(self, element, value):
        return (
            self.loop.run_until_complete(element.set_text_async(value))
        )

    def __set_value(self, element, value):
        return (
            self.loop.run_until_complete(element.set_value_async(value))
        )

    def __type(self, element, text):
        with suppress(Exception):
            element.clear_input()
        element.send_keys(text)

    def __get_position(self, element):
        return (
            self.loop.run_until_complete(element.get_position_async())
        )

    def __get_html(self, element):
        return (
            self.loop.run_until_complete(element.get_html_async())
        )

    def __get_js_attributes(self, element):
        return (
            self.loop.run_until_complete(element.get_js_attributes_async())
        )

    def __get_attribute(self, element, attribute):
        try:
            return element.get_js_attributes()[attribute]
        except Exception:
            if not attribute:
                raise
            try:
                attribute_str = element.get_js_attributes()
                locate = ' %s="' % attribute
                if locate in attribute_str.outerHTML:
                    outer_html = attribute_str.outerHTML
                    attr_start = outer_html.find(locate) + len(locate)
                    attr_end = outer_html.find('"', attr_start)
                    value = outer_html[attr_start:attr_end]
                    return value
            except Exception:
                pass
        return None

    def __get_parent(self, element):
        return self.__add_sync_methods(element.parent)

    def __get_x_scroll_offset(self):
        x_scroll_offset = self.loop.run_until_complete(
            self.page.evaluate("window.pageXOffset")
        )
        return x_scroll_offset or 0

    def __get_y_scroll_offset(self):
        y_scroll_offset = self.loop.run_until_complete(
            self.page.evaluate("window.pageYOffset")
        )
        return y_scroll_offset or 0

    def tile_windows(self, windows=None, max_columns=0):
        """Tile windows and return the grid of tiled windows."""
        driver = self.driver
        if hasattr(driver, "cdp_base"):
            driver = driver.cdp_base
        return self.loop.run_until_complete(
            driver.tile_windows(windows, max_columns)
        )

    def grant_permissions(self, permissions, origin=None):
        """Grant specific permissions to the current window.
        Applies to all origins if no origin is specified."""
        driver = self.driver
        if hasattr(driver, "cdp_base"):
            driver = driver.cdp_base
        return self.loop.run_until_complete(
            driver.grant_permissions(permissions, origin)
        )

    def grant_all_permissions(self):
        """Grant all permissions to the current window for all origins."""
        driver = self.driver
        if hasattr(driver, "cdp_base"):
            driver = driver.cdp_base
        return self.loop.run_until_complete(driver.grant_all_permissions())

    def reset_permissions(self):
        """Reset permissions for all origins on the current window."""
        driver = self.driver
        if hasattr(driver, "cdp_base"):
            driver = driver.cdp_base
        return self.loop.run_until_complete(driver.reset_permissions())

    def get_all_urls(self, absolute=True, selector=None, timeout=None):
        """
        Convenience function that returns all links (a,link,img,script).
        :param absolute:
         Try to build all the links in absolute form
         instead of "as is", often relative.
        :param selector:
         Optionally provide a selector to get the HTML from,
         instead of the entire page.
        :return: List of URLs.
        """
        if not timeout:
            timeout = settings.SMALL_TIMEOUT
        if isinstance(absolute, str) and selector is None:
            # The `selector` is usually first, so the user may get confused.
            # Therefore, if first arg is string, it's probably the selector.
            selector = absolute
            absolute = True
        if selector:
            html = self.find_element(selector, timeout=timeout).get_html()
            soup = self.get_beautiful_soup(html)
            page_url = self.get_current_url()
            return page_utils._get_unique_links(page_url, soup)
        return self.loop.run_until_complete(
            self.page.get_all_urls(absolute=absolute)
        )

    def get_all_cookies(self, *args, **kwargs):
        driver = self.driver
        if hasattr(driver, "cdp_base"):
            driver = driver.cdp_base
        return self.loop.run_until_complete(
            driver.cookies.get_all(*args, **kwargs)
        )

    def set_all_cookies(self, *args, **kwargs):
        driver = self.driver
        if hasattr(driver, "cdp_base"):
            driver = driver.cdp_base
        return self.loop.run_until_complete(
            driver.cookies.set_all(*args, **kwargs)
        )

    def save_cookies(self, *args, **kwargs):
        driver = self.driver
        if hasattr(driver, "cdp_base"):
            driver = driver.cdp_base
        return self.loop.run_until_complete(
            driver.cookies.save(*args, **kwargs)
        )

    def load_cookies(self, *args, **kwargs):
        driver = self.driver
        if hasattr(driver, "cdp_base"):
            driver = driver.cdp_base
        return self.loop.run_until_complete(
            driver.cookies.load(*args, **kwargs)
        )

    def clear_cookies(self):
        driver = self.driver
        if hasattr(driver, "cdp_base"):
            driver = driver.cdp_base
        return self.loop.run_until_complete(driver.cookies.clear())

    def sleep(self, seconds):
        time.sleep(seconds)

    def bring_active_window_to_front(self):
        self.loop.run_until_complete(self.page.bring_to_front())
        self.__add_light_pause()

    def get_active_element(self):
        return self.loop.run_until_complete(
            self.page.js_dumps("document.activeElement")
        )

    def get_active_element_css(self):
        from seleniumbase.js_code import active_css_js

        js_code = active_css_js.get_active_element_css
        js_code = js_code.replace("return getBestSelector", "getBestSelector")
        return self.loop.run_until_complete(self.page.evaluate(js_code))

    def click(self, selector, timeout=None, scroll=True):
        if not timeout:
            timeout = settings.SMALL_TIMEOUT
        self.__slow_mode_pause_if_set()
        element = self.find_element(selector, timeout=timeout)
        if scroll:
            element.scroll_into_view()
        try:
            element.mouse_click()  # Simulated click (NO PyAutoGUI)
        except Exception:
            element.click()  # Standard CDP click (Can be detected)
        self.__slow_mode_pause_if_set()
        if not self.__is_using_fast_mode():
            self.loop.run_until_complete(self.page.wait(0.2))

    def click_active_element(self):
        self.loop.run_until_complete(
            self.page.evaluate("document.activeElement.click()")
        )
        self.__slow_mode_pause_if_set()
        if not self.__is_using_fast_mode():
            self.loop.run_until_complete(self.page.wait(0.2))

    def click_if_visible(self, selector, timeout=0, scroll=True):
        if self.is_element_visible(selector):
            with suppress(Exception):
                self.click(selector, timeout=1, scroll=scroll)
        elif timeout == 0:
            return
        else:
            with suppress(Exception):
                self.find_element(selector, timeout=timeout)
                if self.is_element_visible(selector):
                    self.click(selector, timeout=1)

    def click_visible_elements(self, selector, limit=0, scroll=True):
        """Finds all matching page elements and clicks visible ones in order.
        If a click reloads or opens a new page, the clicking will stop.
        If no matching elements appear, an Exception will be raised.
        If "limit" is set and > 0, will only click that many elements.
        Also clicks elements that become visible from previous clicks.
        Works best for actions such as clicking all checkboxes on a page.
        Example: self.click_visible_elements('input[type="checkbox"]')"""
        elements = self.select_all(selector)
        click_count = 0
        for element in elements:
            if limit and limit > 0 and click_count >= limit:
                return
            try:
                width = 0
                height = 0
                try:
                    position = element.get_position()
                    width = position.width
                    height = position.height
                except Exception:
                    continue
                if (width != 0 or height != 0):
                    if scroll:
                        element.scroll_into_view()
                    try:
                        element.mouse_click()  # Simulated click (NO PyAutoGUI)
                    except Exception:
                        element.click()  # Standard CDP click (Can be detected)
                    click_count += 1
                    time.sleep(0.022)
                    self.__slow_mode_pause_if_set()
                    if not self.__is_using_fast_mode():
                        self.loop.run_until_complete(self.page.wait(0.2))
            except Exception:
                break

    def click_and_hold(self, selector, timeout=None, scroll=True, timeframe=2):
        """(Simulate a mouse click & hold)"""
        if not timeout:
            timeout = settings.SMALL_TIMEOUT
        self.__slow_mode_pause_if_set()
        element = self.find_element(selector, timeout=timeout)
        if scroll:
            element.scroll_into_view()
        element.click_and_hold(timeframe)
        self.__slow_mode_pause_if_set()
        if not self.__is_using_fast_mode():
            self.loop.run_until_complete(self.page.wait(0.2))

    def drag_and_drop(
        self, drag_selector, drop_selector, timeout=None, scroll=True,
    ):
        """(Simulate a mouse drag & drop)"""
        if not timeout:
            timeout = settings.SMALL_TIMEOUT
        self.__slow_mode_pause_if_set()
        self.find_element(drag_selector, timeout=timeout)
        drop_target = self.find_element(drop_selector, timeout=timeout)
        if scroll:
            drop_target.scroll_into_view()
        script = f"""(() => {{
            var e = document.querySelector("{drag_selector}"),
                n = document.querySelector("{drop_selector}"),
                i = 0, o = 0, r = 1,
                a = '',
                s = 'alt' === a || '\ue00a' === a,
                l = 'ctrl' === a || '\ue009' === a,
                c = 'shift' === a || '\ue008' === a,
                u = e.ownerDocument,
                f = e.getBoundingClientRect(),
                g = n ? n.getBoundingClientRect() : f,
                p = f.left + f.width / 2,
                d = f.top + f.height / 2,
                h = g.left + (i || g.width / 2),
                m = g.top + (o || g.height / 2),
                v = u.elementFromPoint(p, d),
                y = u.elementFromPoint(h, m);
            if (!v || !y) {{
                var E = new Error(
                    'source or target element is not interactable');
                throw E.code = 15, E;
            }}
            var _ = {{
                constructor: DataTransfer,
                effectAllowed: null,
                dropEffect: null,
                types: [],
                files: Object.setPrototypeOf([], null),
                _items: Object.setPrototypeOf([], {{
                    add: function(t, e) {{
                        this[this.length] = {{
                            _data: '' + t,
                            kind: 'string',
                            type: e,
                            getAsFile: function() {{}},
                            getAsString: function(t) {{ t(this._data); }}
                        }};
                        _.types.push(e);
                    }},
                    remove: function(t) {{
                        Array.prototype.splice.call(this, 65535 & t, 1);
                        _.types.splice(65535 & t, 1);
                    }},
                    clear: function(t, e) {{
                        this.length = 0;
                        _.types.length = 0;
                    }}
                }}),
                setData: function(t, e) {{
                    this.clearData(t); this._items.add(e, t); }},
                getData: function(t) {{
                    for (
                        var e = this._items.length;
                        e-- && this._items[e].type !== t;);
                    return e >= 0 ? this._items[e]._data : null;
                }},
                clearData: function(t) {{
                    for (
                        var e = this._items.length;
                        e-- && this._items[e].type !== t;);
                    this._items.remove(e);
                }},
                setDragImage: function(t) {{}}
            }};
            function w(t, e, n, i) {{
                for (var o = 0; o < e.length; ++o) {{
                    var r = u.createEvent('MouseEvent');
                    r.initMouseEvent(
                        e[o], !0, !0, u.defaultView,
                        0, 0, 0, p, d, l, s, c, !1, 0, null);
                    t.dispatchEvent(r);
                }}
                i && setTimeout(i, n);
            }}
            function D(t, e, n, i) {{
                var o = u.createEvent('DragEvent');
                o.initMouseEvent(
                    e, !0, !0, u.defaultView, 0, 0,
                    0, p, d, l, s, c, !1, 0, null);
                Object.setPrototypeOf(o, null);
                o.dataTransfer = _;
                Object.setPrototypeOf(o, DragEvent.prototype);
                t.dispatchEvent(o);
                i && setTimeout(i, n);
            }}
            'items' in DataTransfer.prototype && (_.items = _._items);
            w(v, ['pointerdown', 'mousedown'], 1, function() {{
                for (var t = v; t && !t.draggable;) t = t.parentElement;
                if (t && t.contains(v)) {{
                    var e = y.getBoundingClientRect();
                    D(v, 'dragstart', r, function() {{
                        var t = y.getBoundingClientRect();
                        p = t.left + h - e.left;
                        d = t.top + m - e.top;
                        D(y, 'dragenter', 1, function() {{
                            D(y, 'dragover', r, function() {{
                                D(
                                    u.elementFromPoint(p, d),
                                    'drop', 1, function() {{
                                    D(v, 'dragend', 1, function() {{
                                        w(
                                            u.elementFromPoint(p, d),
                                            ['mouseup', 'pointerup']);
                                    }});
                                }});
                            }});
                        }});
                    }});
                }}
            }});
        }})();"""
        self.evaluate(script)
        self.__slow_mode_pause_if_set()
        if not self.__is_using_fast_mode():
            self.loop.run_until_complete(self.page.wait(0.2))

    def mouse_click(self, selector, timeout=None, scroll=True):
        """(Simulate a mouse click)"""
        if not timeout:
            timeout = settings.SMALL_TIMEOUT
        self.__slow_mode_pause_if_set()
        element = self.find_element(selector, timeout=timeout)
        if scroll:
            element.scroll_into_view()
        element.mouse_click()
        self.__slow_mode_pause_if_set()
        if not self.__is_using_fast_mode():
            self.loop.run_until_complete(self.page.wait(0.2))

    def nested_click(self, parent_selector, selector):
        """
        Find parent element and click on child element inside it.
        (This can be used to click on elements inside an iframe.)
        """
        element = self.find_element(parent_selector)
        element.query_selector(selector).mouse_click()
        self.__slow_mode_pause_if_set()
        if not self.__is_using_fast_mode():
            self.loop.run_until_complete(self.page.wait(0.2))

    def get_nested_element(self, parent_selector, selector):
        """(Can be used to find an element inside an iframe)"""
        element = self.find_element(parent_selector)
        return element.query_selector(selector)

    def select_option_by_text(self, dropdown_selector, option):
        element = self.find_element(dropdown_selector)
        element.scroll_into_view()
        options = element.query_selector_all("option")
        for found_option in options:
            if found_option.text.strip() == option.strip():
                try:
                    self.type(dropdown_selector, option)
                except Exception:
                    found_option.select_option()
                return
        raise Exception(
            "Unable to find text option {%s} in dropdown {%s}!"
            % (dropdown_selector, option)
        )

    def select_option_by_index(self, dropdown_selector, option):
        element = self.find_element(dropdown_selector)
        element.scroll_into_view()
        options = element.query_selector_all("option")
        count = 0
        for found_option in options:
            if count == int(option):
                found_option.select_option()
                return
            count += 1
        raise Exception(
            "Unable to find index option {%s} in dropdown {%s}!"
            % (dropdown_selector, option)
        )

    def select_option_by_value(self, dropdown_selector, option):
        element = self.find_element(dropdown_selector)
        element.scroll_into_view()
        options = element.query_selector_all("option")
        for found_option in options:
            if (
                "value" in found_option.attrs
                and str(found_option.attrs["value"]) == str(option)
            ):
                found_option.select_option()
                return
        raise Exception(
            "Unable to find value option {%s} in dropdown {%s}!"
            % (dropdown_selector, option)
        )

    def flash(
        self,
        selector,  # The CSS Selector to flash
        duration=1,  # (seconds) flash duration
        color="44CC88",  # RGB hex flash color
        pause=0,  # (seconds) If 0, the next action starts during flash
    ):
        """Paint a quickly-vanishing dot over an element."""
        selector = self.__convert_to_css_if_xpath(selector)
        element = self.find_element(selector)
        element.scroll_into_view()
        x_offset = self.__get_x_scroll_offset()
        y_offset = self.__get_y_scroll_offset()
        element.flash(duration, color, x_offset, y_offset)
        if pause and isinstance(pause, (int, float)):
            time.sleep(pause)

    def highlight(self, selector, scroll=True, timeout=None):
        """Highlight an element with multi-colors."""
        if not timeout:
            timeout = settings.SMALL_TIMEOUT
        selector = self.__convert_to_css_if_xpath(selector)
        element = self.find_element(selector, timeout=timeout)
        if scroll:
            element.scroll_into_view()
        x_offset = self.__get_x_scroll_offset()
        y_offset = self.__get_y_scroll_offset()
        element.flash(0.46, "44CC88", x_offset, y_offset)
        time.sleep(0.15)
        element.flash(0.42, "8844CC", x_offset, y_offset)
        time.sleep(0.15)
        element.flash(0.38, "CC8844", x_offset, y_offset)
        time.sleep(0.15)
        element.flash(0.30, "44CC88", x_offset, y_offset)
        time.sleep(0.30)

    def highlight_if_visible(self, selector, scroll=True, timeout=0):
        if self.is_element_visible(selector):
            with suppress(Exception):
                self.highlight(selector, scroll=scroll, timeout=1)
        elif timeout == 0:
            return
        else:
            with suppress(Exception):
                self.find_element(selector, timeout=timeout)
                self.sleep(0.1)
                if self.is_element_visible(selector):
                    self.highlight(selector, scroll=scroll, timeout=1)

    def focus(self, selector, timeout=None):
        if not timeout:
            timeout = settings.SMALL_TIMEOUT
        element = self.find_element(selector, timeout=timeout)
        element.scroll_into_view()
        element.focus()

    def highlight_overlay(self, selector):
        self.find_element(selector).highlight_overlay()

    def get_parent(self, element):
        if isinstance(element, str):
            element = self.select(element)
        return self.__add_sync_methods(element.parent)

    def remove_element(self, selector):
        self.select(selector).remove_from_dom()

    def remove_from_dom(self, selector):
        self.select(selector).remove_from_dom()

    def remove_elements(self, selector):
        """Remove all elements on the page that match the selector."""
        css_selector = self.__convert_to_css_if_xpath(selector)
        css_selector = re.escape(css_selector)  # Add "\\" to special chars
        css_selector = js_utils.escape_quotes_if_needed(css_selector)
        js_code = (
            """var $elements = document.querySelectorAll('%s');
            var index = 0, length = $elements.length;
            for(; index < length; index++){
            $elements[index].remove();}"""
            % css_selector
        )
        with suppress(Exception):
            self.loop.run_until_complete(self.page.evaluate(js_code))

    def send_keys(self, selector, text, timeout=None):
        if not timeout:
            timeout = settings.SMALL_TIMEOUT
        self.__slow_mode_pause_if_set()
        element = self.select(selector, timeout=timeout)
        element.scroll_into_view()
        if text.endswith("\n") or text.endswith("\r"):
            text = text[:-1] + "\r\n"
        elif (
            element.tag_name == "textarea"
            and "\n" in text
            and "\r" not in text
        ):
            text = text.replace("\n", "\r")
        element.send_keys(text)
        self.__slow_mode_pause_if_set()
        self.loop.run_until_complete(self.page.sleep(0.025))

    def fast_keys(self, selector, text, timeout=None):
        """Similar to send_keys(), but presses keys at full speed.
        This method DOES NOT clear the text field before pressing."""
        if not timeout:
            timeout = settings.SMALL_TIMEOUT
        self.__slow_mode_pause_if_set()
        element = self.select(selector, timeout=timeout)
        element.scroll_into_view()
        if text.endswith("\n") or text.endswith("\r"):
            text = text[:-1] + "\r\n"
        elif (
            element.tag_name == "textarea"
            and "\n" in text
            and "\r" not in text
        ):
            text = text.replace("\n", "\r")
        element.send_keys(text, fast=True)
        self.__slow_mode_pause_if_set()
        self.loop.run_until_complete(self.page.sleep(0.025))

    def press_keys(self, selector, text, timeout=None):
        """Similar to send_keys(), but presses keys at human speed."""
        if not timeout:
            timeout = settings.SMALL_TIMEOUT
        self.__slow_mode_pause_if_set()
        element = self.select(selector, timeout=timeout)
        element.scroll_into_view()
        element.send_keys(text, add_delay=True)
        self.__slow_mode_pause_if_set()
        self.loop.run_until_complete(self.page.sleep(0.025))

    def type(self, selector, text, timeout=None):
        """Similar to send_keys(), but clears the text field first."""
        if not timeout:
            timeout = settings.SMALL_TIMEOUT
        self.__slow_mode_pause_if_set()
        element = self.select(selector, timeout=timeout)
        element.scroll_into_view()
        with suppress(Exception):
            element.clear_input()
        if text.endswith("\n") or text.endswith("\r"):
            text = text[:-1] + "\r\n"
        elif (
            element.tag_name == "textarea"
            and "\n" in text
            and "\r" not in text
        ):
            text = text.replace("\n", "\r")
        element.send_keys(text)
        self.__slow_mode_pause_if_set()
        self.loop.run_until_complete(self.page.sleep(0.025))

    def fast_type(self, selector, text, timeout=None):
        """Similar to type(), but presses keys at full speed.
        This method clears the text field before typing.
        (Don't use if going for stealth. This is just for speed.)"""
        if not timeout:
            timeout = settings.SMALL_TIMEOUT
        self.__slow_mode_pause_if_set()
        element = self.select(selector, timeout=timeout)
        element.scroll_into_view()
        with suppress(Exception):
            element.clear_input()
        element.send_keys(text, fast=True)
        self.__slow_mode_pause_if_set()
        self.loop.run_until_complete(self.page.sleep(0.025))

    def clear_input(self, selector, timeout=None):
        if not timeout:
            timeout = settings.SMALL_TIMEOUT
        self.__slow_mode_pause_if_set()
        element = self.select(selector, timeout=timeout)
        element.scroll_into_view()
        element.clear_input()
        self.__slow_mode_pause_if_set()
        self.loop.run_until_complete(self.page.sleep(0.025))

    def clear(self, selector, timeout=None):
        """Same as clear_input(), which clears the text field."""
        self.clear_input(selector=selector, timeout=timeout)

    def set_value(self, selector, text, timeout=None):
        """Similar to send_keys(), but clears the text field first."""
        if not timeout:
            timeout = settings.SMALL_TIMEOUT
        self.__slow_mode_pause_if_set()
        selector = self.__convert_to_css_if_xpath(selector)
        element = self.select(selector, timeout=timeout)
        element.scroll_into_view()
        press_enter = False
        if text.endswith("\n"):
            text = text[:-1]
            press_enter = True
        value = js_utils.escape_quotes_if_needed(re.escape(text))
        css_selector = re.escape(selector)
        css_selector = js_utils.escape_quotes_if_needed(css_selector)
        set_value_script = (
            """m_elm = document.querySelector('%s');"""
            """m_elm.value = '%s';""" % (css_selector, value)
        )
        self.loop.run_until_complete(self.page.evaluate(set_value_script))
        the_type = self.get_element_attribute(selector, "type")
        if the_type == "range":
            # Some input sliders need a mouse event to trigger listeners.
            with suppress(Exception):
                mouse_move_script = (
                    """m_elm = document.querySelector('%s');"""
                    """m_evt = new Event('mousemove');"""
                    """m_elm.dispatchEvent(m_evt);""" % css_selector
                )
                self.loop.run_until_complete(
                    self.page.evaluate(mouse_move_script)
                )
        elif press_enter:
            self.__add_light_pause()
            self.send_keys(selector, "\n")
        self.__slow_mode_pause_if_set()
        self.loop.run_until_complete(self.page.sleep(0.025))

    def submit(self, selector):
        element = self.find_element(selector, timeout=1)
        try:
            element.press_keys("\n")
        except Exception:
            submit_script = (
                """
                const el = document.querySelector('%s');
                const form = el.form ?? el.closest('form');
                form.requestSubmit();
                """ % selector
            )
            self.loop.run_until_complete(self.page.evaluate(submit_script))

    def evaluate(self, expression):
        """Run a JavaScript expression and return the result."""
        expression = expression.strip()
        exp_list = expression.split("\n")
        if exp_list and exp_list[-1].strip().startswith("return "):
            expression = (
                "\n".join(exp_list[0:-1]) + "\n"
                + exp_list[-1].strip()[len("return "):]
            ).strip()
        return self.loop.run_until_complete(self.page.evaluate(expression))

    def execute_script(self, expression):
        return self.evaluate(expression)

    def js_dumps(self, obj_name):
        """Similar to evaluate(), but for dictionary results."""
        if obj_name.startswith("return "):
            obj_name = obj_name[len("return "):]
        return self.loop.run_until_complete(self.page.js_dumps(obj_name))

    def maximize(self):
        try:
            if self.get_window()[1].window_state.value == "maximized":
                return
            elif self.get_window()[1].window_state.value == "minimized":
                self.loop.run_until_complete(self.page.maximize())
                time.sleep(0.044)
            return self.loop.run_until_complete(self.page.maximize())
        except Exception:
            with suppress(Exception):
                width = self.evaluate("screen.availWidth;")
                height = self.evaluate("screen.availHeight;")
                self.__set_window_rect(0, 0, width, height)
                return

    def minimize(self):
        if self.get_window()[1].window_state.value != "minimized":
            return self.loop.run_until_complete(self.page.minimize())

    def medimize(self):
        if self.get_window()[1].window_state.value == "minimized":
            self.loop.run_until_complete(self.page.medimize())
            time.sleep(0.044)
        return self.loop.run_until_complete(self.page.medimize())

    def __set_window_rect(self, x, y, width, height, uc_lock=False):
        if uc_lock:
            gui_lock = FileLock(constants.MultiBrowser.PYAUTOGUILOCK)
            with gui_lock:
                self.__make_sure_pyautogui_lock_is_writable()
                if self.get_window()[1].window_state.value == "minimized":
                    self.loop.run_until_complete(
                        self.page.set_window_size(
                            left=x, top=y, width=width, height=height)
                    )
                    time.sleep(0.044)
                return self.loop.run_until_complete(
                    self.page.set_window_size(
                        left=x, top=y, width=width, height=height)
                )
        else:
            if self.get_window()[1].window_state.value == "minimized":
                self.loop.run_until_complete(
                    self.page.set_window_size(
                        left=x, top=y, width=width, height=height)
                )
                time.sleep(0.044)
            return self.loop.run_until_complete(
                self.page.set_window_size(
                    left=x, top=y, width=width, height=height)
            )

    def set_window_rect(self, x, y, width, height):
        return self.__set_window_rect(x, y, width, height, uc_lock=True)

    def reset_window_size(self):
        x = settings.WINDOW_START_X
        y = settings.WINDOW_START_Y
        width = settings.CHROME_START_WIDTH
        height = settings.CHROME_START_HEIGHT
        self.__set_window_rect(x, y, width, height, uc_lock=True)
        self.__add_light_pause()

    def open_new_window(self, url=None, switch_to=True):
        return self.open_new_tab(url=url, switch_to=switch_to)

    def switch_to_window(self, window):
        self.switch_to_tab(window)

    def switch_to_newest_window(self):
        self.switch_to_tab(-1)

    def open_new_tab(self, url=None, switch_to=True, **kwargs):
        """Opens a new tab in the web browser.
        If `switch_to=True` (default), it becomes the active tab.
        (The active tab is the one being controlled by CDP Mode.)
        (Only one browser tab can be active at a single time.)"""
        driver = self.driver
        if not isinstance(url, str):
            url = "about:blank"
        if url and not page_utils.is_valid_url(url):
            new_url = "https://" + url
            if not page_utils.is_valid_url(new_url):
                raise Exception(f"Invalid URL: {url}")
            else:
                url = new_url
        if hasattr(driver, "cdp_base"):
            try:
                self.loop.run_until_complete(
                    self.page.get(url, new_tab=True, **kwargs)
                )
            except Exception:
                original_targets = self.loop.run_until_complete(
                    self.page.send(mycdp.target.get_targets())
                )
                tab_url = driver.cdp_base.tabs[0].websocket_url
                if not self.driver.is_connected():
                    self.driver.connect()
                self.driver.open_new_tab()
                targets = self.loop.run_until_complete(
                    self.page.send(mycdp.target.get_targets())
                )
                new_targets = []
                for target in targets:
                    if target not in original_targets:
                        new_targets.append(target)
                if new_targets:
                    found_target = new_targets[0]
                    t_str = str(new_targets[0])
                    target_id = (
                        t_str.split("target_id=TargetID('")[-1].split("')")[0]
                    )
                    pre_tab_url = tab_url.split("/page/")[0] + "/page/"
                    new_tab_url = pre_tab_url + target_id
                    new_tab = cdp_tab.Tab(
                        new_tab_url, found_target, driver.cdp_base
                    )
                    driver.cdp_base.targets.append(new_tab)
                    driver.cdp_base.tabs.append(new_tab)
                    self.driver.disconnect()
                    self.switch_to_newest_tab()
                    self.goto(url)
                    return
                elif getattr(sb_config, "guest_mode", None):
                    print("  open_new_tab() failed! (Known Guest Mode issue)")
            if switch_to:
                self.switch_to_newest_tab()
            return

        target_id = self.loop.run_until_complete(
            self.page.send(mycdp.target.create_target(url))
        )
        if not target_id and getattr(sb_config, "guest_mode", None):
            print("  open_new_tab() failed! (Known Guest Mode issue)")
        found_target = None
        targets = self.loop.run_until_complete(
            self.page.send(mycdp.target.get_targets())
        )
        if target_id:
            for target in targets:
                if str(target_id) in str(target):
                    found_target = target
                    break
        if found_target:
            tab_url = driver.tabs[0].websocket_url
            pre_tab_url = tab_url.split("/page/")[0] + "/page/"
            new_tab_url = pre_tab_url + target_id
            new_tab = cdp_tab.Tab(new_tab_url, found_target, driver)
            # driver.targets.append(new_tab)  # (Caused Issue #4533)
            driver.tabs.append(new_tab)
        if switch_to:
            self.switch_to_newest_tab()

    def switch_to_tab(self, tab):
        """Switches CDP control to the tab given.
        `tab` can be either the tab number (e.g. 0),
        or a `cdp_util.Tab` object."""
        driver = self.driver
        if hasattr(driver, "cdp_base"):
            driver = driver.cdp_base
        if isinstance(tab, int):
            self.page = driver.tabs[tab]
        elif isinstance(tab, cdp_util.Tab):
            self.page = tab
        else:
            raise Exception("`tab` must be an int or a Tab type!")
        self.bring_active_window_to_front()

    def switch_to_newest_tab(self):
        """Switches CDP control to newest tab that's still open."""
        self.switch_to_tab(-1)

    def close_active_tab(self):
        """Close the active tab.
        The active tab is the one currenly controlled by CDP.
        The active tab might not be the currently visible tab.
        When pages open new tabs, they aren't active at first.
        To switch the active tab, call: sb.switch_to_tab(tab).
        This method should be followed by one of these methods
        to prevent `websockets.exceptions.InvalidStatus:`
        `server rejected WebSocket connection: HTTP 500`:
            * sb.switch_to_newest_tab()
            * sb.switch_to_tab(tab)
        """
        return self.loop.run_until_complete(self.page.close())

    def get_active_tab(self):
        """Return the active tab.
        The active tab is the one currenly controlled by CDP.
        The active tab might not be the currently visible tab.
        When pages open new tabs, they aren't active at first.
        To switch the active tab, call: sb.switch_to_tab(tab)
        or sb.switch_to_newest_tab()."""
        return self.page

    def get_tabs(self):
        driver = self.driver
        if hasattr(driver, "cdp_base"):
            driver = driver.cdp_base
        return driver.tabs

    def get_window(self):
        return self.loop.run_until_complete(self.page.get_window())

    def get_numeric_text(self, selector="body", timeout=None):
        if not timeout:
            timeout = settings.SMALL_TIMEOUT
        start_ms = time.time() * 1000.0
        stop_ms = start_ms + (timeout * 1000.0)
        element = None
        failure = False
        message = ""
        all_text = None
        plural = "s"
        if timeout == 1:
            plural = ""
        try:
            element = self.find_element(selector, timeout=timeout)
        except Exception:
            failure = True
            msg = "\n Element {%s} was not found after %s second%s!"
            message = msg % (selector, timeout, plural)
        if failure:
            raise Exception(message)
        for i in range(int(timeout * 10)):
            with suppress(Exception):
                element = self.find_element(selector, timeout=0.1)
            all_text = element.text_all.strip()
            if len(all_text) > 0 and shared_utils.is_numeric(all_text):
                return all_text
            now_ms = time.time() * 1000.0
            if now_ms >= stop_ms:
                break
            time.sleep(0.1)
        message = (
            "Element text for {%s} was not numeric after %s second%s!"
            " (Actual text was {%s})"
            % (selector, timeout, plural, all_text)
        )
        raise Exception(message)

    def get_text(self, selector="body", timeout=None):
        if not timeout:
            timeout = settings.SMALL_TIMEOUT
        return self.find_element(selector, timeout=timeout).text_all

    def get_title(self):
        """Returns the title of the current web page."""
        script = "document.title"
        for i in range(6):
            # If getting the title before the page has loaded enough,
            # then the title may be empty. Delay a bit and try again.
            title = self.loop.run_until_complete(self.page.evaluate(script))
            if title.strip():
                return title
            time.sleep(0.25)

    def get_page_title(self):
        """Same as get_title(), which returns the current page title."""
        return self.get_title()

    def get_current_url(self):
        return self.loop.run_until_complete(
            self.page.evaluate("window.location.href")
        )

    def get_origin(self):
        return self.loop.run_until_complete(
            self.page.evaluate("window.location.origin")
        )

    def get_html(self, include_shadow_dom=True):
        return self.get_page_source(
            include_shadow_dom=include_shadow_dom
        )

    def get_page_source(self, include_shadow_dom=True):
        if include_shadow_dom:
            return self.find_element("html").get_html()
        try:
            source = self.loop.run_until_complete(
                self.page.evaluate("document.documentElement.outerHTML")
            )
        except Exception:
            time.sleep(constants.UC.CDP_MODE_OPEN_WAIT)
            source = self.loop.run_until_complete(
                self.page.evaluate("document.documentElement.outerHTML")
            )
        return source

    def get_beautiful_soup(self, source=None):
        """BeautifulSoup is a toolkit for dissecting an HTML document
        and extracting what you need. It's great for screen-scraping!
        See: https://www.crummy.com/software/BeautifulSoup/bs4/doc/ """
        from bs4 import BeautifulSoup

        if not source:
            with suppress(Exception):
                self.wait_for_element_visible(
                    "body", timeout=settings.MINI_TIMEOUT
                )
            source = self.get_page_source()
        return BeautifulSoup(source, "html.parser")

    def get_user_agent(self):
        return self.loop.run_until_complete(
            self.page.evaluate("navigator.userAgent")
        )

    def get_cookie_string(self):
        return self.loop.run_until_complete(
            self.page.evaluate("document.cookie")
        )

    def get_locale_code(self):
        return self.loop.run_until_complete(
            self.page.evaluate("navigator.language || navigator.languages[0]")
        )

    def get_local_storage_item(self, key):
        js_code = """localStorage.getItem('%s');""" % key
        with suppress(Exception):
            return self.loop.run_until_complete(self.page.evaluate(js_code))

    def get_session_storage_item(self, key):
        js_code = """sessionStorage.getItem('%s');""" % key
        with suppress(Exception):
            return self.loop.run_until_complete(self.page.evaluate(js_code))

    def get_screen_rect(self):
        coordinates = self.loop.run_until_complete(
            self.page.js_dumps("window.screen")
        )
        return coordinates

    def get_window_rect(self):
        coordinates = {}
        innerWidth = self.loop.run_until_complete(
            self.page.evaluate("window.innerWidth")
        )
        innerHeight = self.loop.run_until_complete(
            self.page.evaluate("window.innerHeight")
        )
        outerWidth = self.loop.run_until_complete(
            self.page.evaluate("window.outerWidth")
        )
        outerHeight = self.loop.run_until_complete(
            self.page.evaluate("window.outerHeight")
        )
        pageXOffset = self.loop.run_until_complete(
            self.page.evaluate("window.pageXOffset")
        )
        pageYOffset = self.loop.run_until_complete(
            self.page.evaluate("window.pageYOffset")
        )
        scrollX = self.loop.run_until_complete(
            self.page.evaluate("window.scrollX")
        )
        scrollY = self.loop.run_until_complete(
            self.page.evaluate("window.scrollY")
        )
        screenLeft = self.loop.run_until_complete(
            self.page.evaluate("window.screenLeft")
        )
        screenTop = self.loop.run_until_complete(
            self.page.evaluate("window.screenTop")
        )
        x = self.loop.run_until_complete(
            self.page.evaluate("window.screenX")
        )
        y = self.loop.run_until_complete(
            self.page.evaluate("window.screenY")
        )
        coordinates["innerWidth"] = innerWidth
        coordinates["innerHeight"] = innerHeight
        coordinates["outerWidth"] = outerWidth
        coordinates["outerHeight"] = outerHeight
        coordinates["width"] = outerWidth
        coordinates["height"] = outerHeight
        coordinates["pageXOffset"] = pageXOffset if pageXOffset else 0
        coordinates["pageYOffset"] = pageYOffset if pageYOffset else 0
        coordinates["scrollX"] = scrollX if scrollX else 0
        coordinates["scrollY"] = scrollY if scrollY else 0
        coordinates["screenLeft"] = screenLeft if screenLeft else 0
        coordinates["screenTop"] = screenTop if screenTop else 0
        coordinates["x"] = x if x else 0
        coordinates["y"] = y if y else 0
        return coordinates

    def get_window_size(self):
        coordinates = {}
        outerWidth = self.loop.run_until_complete(
            self.page.evaluate("window.outerWidth")
        )
        outerHeight = self.loop.run_until_complete(
            self.page.evaluate("window.outerHeight")
        )
        coordinates["width"] = outerWidth
        coordinates["height"] = outerHeight
        return coordinates

    def get_window_position(self):
        coordinates = {}
        x = self.loop.run_until_complete(
            self.page.evaluate("window.screenX")
        )
        y = self.loop.run_until_complete(
            self.page.evaluate("window.screenY")
        )
        coordinates["x"] = x if x else 0
        coordinates["y"] = y if y else 0
        return coordinates

    def get_element_rect(self, selector, timeout=None):
        if not timeout:
            timeout = settings.SMALL_TIMEOUT
        selector = self.__convert_to_css_if_xpath(selector)
        element = self.select(selector, timeout=timeout)
        self.__add_light_pause()
        coordinates = None
        if ":contains(" in selector:
            position = element.get_position()
            x = position.x
            y = position.y
            width = position.width
            height = position.height
            coordinates = {"x": x, "y": y, "width": width, "height": height}
        else:
            coordinates = self.loop.run_until_complete(
                self.page.js_dumps(
                    """document.querySelector('%s').getBoundingClientRect()"""
                    % js_utils.escape_quotes_if_needed(re.escape(selector))
                )
            )
        return coordinates

    def get_element_size(self, selector, timeout=None):
        if not timeout:
            timeout = settings.SMALL_TIMEOUT
        element_rect = self.get_element_rect(selector, timeout=timeout)
        coordinates = {}
        coordinates["width"] = element_rect["width"]
        coordinates["height"] = element_rect["height"]
        return coordinates

    def get_element_position(self, selector, timeout=None):
        if not timeout:
            timeout = settings.SMALL_TIMEOUT
        element_rect = self.get_element_rect(selector, timeout=timeout)
        coordinates = {}
        coordinates["x"] = element_rect["x"]
        coordinates["y"] = element_rect["y"]
        return coordinates

    def get_gui_element_rect(self, selector, timeout=None):
        """(Coordinates are relative to the screen. Not the window.)"""
        if not timeout:
            timeout = settings.SMALL_TIMEOUT
        element_rect = self.get_element_rect(selector, timeout=timeout)
        e_width = element_rect["width"]
        e_height = element_rect["height"]
        window_rect = self.get_window_rect()
        w_bottom_y = window_rect["y"] + window_rect["height"]
        viewport_height = window_rect["innerHeight"]
        x = window_rect["x"] + element_rect["x"]
        y = w_bottom_y - viewport_height + element_rect["y"]
        y_scroll_offset = window_rect["pageYOffset"]
        if (
            hasattr(sb_config, "_cdp_browser")
            and sb_config._cdp_browser == "opera"
        ):
            # Handle special case where Opera side panel shifts coordinates
            x_offset = window_rect["outerWidth"] - window_rect["innerWidth"]
            if x_offset > 56:
                x_offset = 56
            elif x_offset < 22:
                x_offset = 0
            x = x + x_offset
        y = y - y_scroll_offset
        x = x + window_rect["scrollX"]
        y = y + window_rect["scrollY"]
        return ({"height": e_height, "width": e_width, "x": x, "y": y})

    def get_gui_element_center(self, selector, timeout=None):
        """(Coordinates are relative to the screen. Not the window.)"""
        if not timeout:
            timeout = settings.SMALL_TIMEOUT
        element_rect = self.get_gui_element_rect(selector, timeout=timeout)
        e_width = element_rect["width"]
        e_height = element_rect["height"]
        e_x = element_rect["x"]
        e_y = element_rect["y"]
        return ((e_x + e_width / 2.0) + 0.5, (e_y + e_height / 2.0) + 0.5)

    def get_document(self):
        return self.loop.run_until_complete(self.page.get_document())

    def get_flattened_document(self):
        return self.loop.run_until_complete(self.page.get_flattened_document())

    def get_element_attributes(self, selector, timeout=None):
        if not timeout:
            timeout = settings.SMALL_TIMEOUT
        selector = self.__convert_to_css_if_xpath(selector)
        self.find_element(selector, timeout=timeout)
        return self.loop.run_until_complete(
            self.page.js_dumps(
                """document.querySelector('%s')"""
                % js_utils.escape_quotes_if_needed(re.escape(selector))
            )
        )

    def get_element_attribute(self, selector, attribute, timeout=None):
        """Find an element and return the value of an attribute.
        Raises an exception if there's no such element or attribute."""
        if not timeout:
            timeout = settings.SMALL_TIMEOUT
        selector = self.__convert_to_css_if_xpath(selector)
        attributes = self.get_element_attributes(selector, timeout=timeout)
        with suppress(Exception):
            return attributes[attribute]
        locate = ' %s="' % attribute
        value = self.get_attribute(selector, attribute)
        if not value and locate not in attributes:
            raise KeyError(attribute)
        return value

    def get_attribute(self, selector, attribute, timeout=None):
        """Find an element and return the value of an attribute.
        If the element doesn't exist: Raises an exception.
        If the attribute doesn't exist: Returns None."""
        if not timeout:
            timeout = settings.SMALL_TIMEOUT
        element = self.find_element(selector, timeout=timeout)
        return element.get_attribute(attribute)

    def get_element_html(self, selector, timeout=None):
        """Find an element and return the outerHTML."""
        if not timeout:
            timeout = settings.SMALL_TIMEOUT
        selector = self.__convert_to_css_if_xpath(selector)
        self.find_element(selector, timeout=timeout)
        self.__add_light_pause()
        return self.loop.run_until_complete(
            self.page.evaluate(
                """document.querySelector('%s').outerHTML"""
                % js_utils.escape_quotes_if_needed(re.escape(selector))
            )
        )

    def get_mfa_code(self, totp_key=None):
        """Returns a time-based one-time password based on the Google
        Authenticator algorithm for multi-factor authentication."""
        return shared_utils.get_mfa_code(totp_key)

    def enter_mfa_code(self, selector, totp_key=None, timeout=None):
        if not timeout:
            timeout = settings.SMALL_TIMEOUT
        mfa_code = self.get_mfa_code(totp_key)
        self.type(selector, mfa_code + "\n", timeout=timeout)

    def activate_messenger(self):
        js_utils.activate_messenger(self)
        self.__add_light_pause()

    def set_messenger_theme(
        self, theme="default", location="default", max_messages="default"
    ):
        """Sets a theme for posting messages.
        Themes: ["flat", "future", "block", "air", "ice"]
        Locations: ["top_left", "top_center", "top_right",
                    "bottom_left", "bottom_center", "bottom_right"]
        max_messages: The limit of concurrent messages to display."""
        if not theme:
            theme = "default"  # "flat"
        if not location:
            location = "default"  # "bottom_right"
        if not max_messages:
            max_messages = "default"  # "8"
        else:
            max_messages = str(max_messages)  # Value must be in string format
        js_utils.set_messenger_theme(
            self,
            theme=theme,
            location=location,
            max_messages=max_messages,
        )
        self.__add_light_pause()

    def post_message(self, message, duration=None, pause=True, style="info"):
        """Post a message on the screen with Messenger.
        Arguments:
            message: The message to display.
            duration: The time until the message vanishes. (Default: 2.55s)
            pause: If True, the program waits until the message completes.
            style: "info", "success", or "error"."""
        driver = self.driver
        if hasattr(driver, "cdp_base"):
            driver = driver.cdp_base
        if style not in ["info", "success", "error"]:
            style = "info"
        if not duration:
            duration = settings.DEFAULT_MESSAGE_DURATION
        if (
            (
                driver.config.headless
                or (hasattr(sb_config, "xvfb") and sb_config.xvfb)
            )
            and float(duration) > 0.75
        ):
            duration = 0.75
        try:
            js_utils.post_message(self, message, duration, style=style)
        except Exception:
            print(" * %s message: %s" % (style.upper(), message))
        if pause:
            duration = float(duration) + 0.15
            time.sleep(float(duration))

    def download_file(self, file_url):
        """Download a file from a URL.
        The default download location is: "./downloaded_files/"."""
        self.loop.run_until_complete(
            self.page.download_file(file_url)
        )

    def save_file_as(self, file_url, new_file_name):
        """Download a file from a URL and rename it.
        The default download location is: "./downloaded_files/"."""
        self.loop.run_until_complete(
            self.page.download_file(file_url, new_file_name)
        )

    def assert_downloaded_file(self, file, timeout=None):
        """Asserts that the file exists in SeleniumBase's [Downloads Folder].
        For browser click-initiated downloads, SeleniumBase will override
            the system [Downloads Folder] to be "./downloaded_files/".
        @Params
        file - The filename of the downloaded file.
        timeout - The time (seconds) to wait for the download to complete.
        browser - If True, uses the path set by click-initiated downloads."""
        downloads_folder = constants.Files.DOWNLOADS_FOLDER
        abs_path = os.path.abspath(".")
        downloads_path = os.path.join(abs_path, downloads_folder)
        if not timeout:
            timeout = settings.LARGE_TIMEOUT
        start_ms = time.time() * 1000.0
        stop_ms = start_ms + (timeout * 1000.0)
        downloaded_file_path = os.path.join(downloads_path, file)
        found = False
        for x in range(int(timeout)):
            shared_utils.check_if_time_limit_exceeded()
            try:
                self.assert_true(
                    os.path.exists(downloaded_file_path),
                    "File [%s] was not found in the downloads folder [%s]!"
                    % (file, downloads_path),
                )
                found = True
                break
            except Exception:
                now_ms = time.time() * 1000.0
                if now_ms >= stop_ms:
                    break
                time.sleep(1)
        if not found and not os.path.exists(downloaded_file_path):
            plural = "s"
            if timeout == 1:
                plural = ""
            message = (
                "File {%s} was not found in the downloads folder {%s} "
                "after %s second%s! (Or the download didn't complete!)"
                % (file, downloads_path, timeout, plural)
            )
            from seleniumbase.common.exceptions import NoSuchFileException
            raise NoSuchFileException(message)
        return True

    def get_path_of_downloaded_file(self, file):
        """This assumes the default location of SeleniumBase downloads,
        which is the "./downloaded_files/" folder where scripts run."""
        downloads_folder = constants.Files.DOWNLOADS_FOLDER
        abs_path = os.path.abspath(".")
        downloads_path = os.path.join(abs_path, downloads_folder)
        return os.path.join(downloads_path, file)

    def set_download_path(self, path):
        """Set a new download path for click-initiated downloads.
        (For Pure CDP Mode sync format only! -> sb_cdp.)
        The default download location is: "./downloaded_files/".
        Convenience methods such as assert_downloaded_file(file)
        will still expect the default location."""
        self.loop.run_until_complete(self.page.set_download_path(path))

    def set_locale(self, locale):
        """(Settings will take effect on the next page load)"""
        self.loop.run_until_complete(self.page.set_locale(locale))

    def set_local_storage_item(self, key, value):
        js_code = """localStorage.setItem('%s','%s');""" % (key, value)
        with suppress(Exception):
            self.loop.run_until_complete(self.page.evaluate(js_code))

    def set_session_storage_item(self, key, value):
        js_code = """sessionStorage.setItem('%s','%s');""" % (key, value)
        with suppress(Exception):
            self.loop.run_until_complete(self.page.evaluate(js_code))

    def set_attributes(self, selector, attribute, value):
        """This method uses JavaScript to set/update a common attribute.
        All matching selectors from querySelectorAll() are used.
        Example => (Make all links on a website redirect to Google):
        self.set_attributes("a", "href", "https://google.com")"""
        attribute = re.escape(attribute)
        attribute = js_utils.escape_quotes_if_needed(attribute)
        value = re.escape(value)
        value = js_utils.escape_quotes_if_needed(value)
        css_selector = self.__convert_to_css_if_xpath(selector)
        css_selector = re.escape(css_selector)  # Add "\\" to special chars
        css_selector = js_utils.escape_quotes_if_needed(css_selector)
        js_code = (
            """var $elements = document.querySelectorAll('%s');
            var index = 0, length = $elements.length;
            for(; index < length; index++){
            $elements[index].setAttribute('%s','%s');}""" % (
                css_selector,
                attribute,
                value,
            )
        )
        with suppress(Exception):
            self.loop.run_until_complete(self.page.evaluate(js_code))

    def is_attribute_present(self, selector, attribute, value=None):
        try:
            element = self.find_element(selector, timeout=0.1)
            found_value = element.get_attribute(attribute)
            if found_value is None:
                return False
            if value is not None:
                if found_value == value:
                    return True
                else:
                    return False
            else:
                return True
        except Exception:
            return False

    def is_online(self):
        js_code = "navigator.onLine;"
        return self.loop.run_until_complete(self.page.evaluate(js_code))

    def __make_sure_pyautogui_lock_is_writable(self):
        with suppress(Exception):
            shared_utils.make_writable(constants.MultiBrowser.PYAUTOGUILOCK)

    def __verify_pyautogui_has_a_headed_browser(self):
        """PyAutoGUI requires a headed browser so that it can
        focus on the correct element when performing actions."""
        driver = self.driver
        if hasattr(driver, "cdp_base"):
            driver = driver.cdp_base
        if driver.config.headless:
            raise Exception(
                "PyAutoGUI can't be used in headless mode!"
            )

    def __install_pyautogui_if_missing(self):
        self.__verify_pyautogui_has_a_headed_browser()
        driver = self.driver
        if hasattr(driver, "cdp_base"):
            driver = driver.cdp_base
        pip_find_lock = fasteners.InterProcessLock(
            constants.PipInstall.FINDLOCK
        )
        with pip_find_lock:  # Prevent issues with multiple processes
            with suppress(Exception):
                shared_utils.make_writable(constants.PipInstall.FINDLOCK)
            try:
                import pyautogui
                with suppress(Exception):
                    use_pyautogui_ver = constants.PyAutoGUI.VER
                    u_pv = shared_utils.make_version_tuple(use_pyautogui_ver)
                    pv = shared_utils.make_version_tuple(pyautogui.__version__)
                    if pv < u_pv:
                        del pyautogui  # To get newer ver
                        shared_utils.pip_install("pyautogui", version="Latest")
                        import pyautogui
            except Exception:
                print("\nPyAutoGUI required! Installing now...")
                shared_utils.pip_install("pyautogui", version="Latest")
                try:
                    import pyautogui
                except Exception:
                    if (
                        shared_utils.is_linux()
                        and (
                            not sb_config.headed
                            or (hasattr(sb_config, "xvfb") and sb_config.xvfb)
                        )
                        and not driver.config.headless
                        and (
                            not hasattr(sb_config, "_virtual_display")
                            or not sb_config._virtual_display
                        )
                    ):
                        from sbvirtualdisplay import Display
                        xvfb_width = 1920  # Previously 1366
                        xvfb_height = 1080  # Previously 768
                        if (
                            hasattr(sb_config, "_xvfb_width")
                            and sb_config._xvfb_width
                            and isinstance(sb_config._xvfb_width, int)
                            and hasattr(sb_config, "_xvfb_height")
                            and sb_config._xvfb_height
                            and isinstance(sb_config._xvfb_height, int)
                        ):
                            xvfb_width = sb_config._xvfb_width
                            xvfb_height = sb_config._xvfb_height
                            if xvfb_width < 1024:
                                xvfb_width = 1024
                            sb_config._xvfb_width = xvfb_width
                            if xvfb_height < 768:
                                xvfb_height = 768
                            sb_config._xvfb_height = xvfb_height
                        with suppress(Exception):
                            xvfb_display = Display(
                                visible=True,
                                size=(xvfb_width, xvfb_height),
                                backend="xvfb",
                                use_xauth=True,
                            )
                            if "--debug-display" in sys.argv:
                                print(
                                    "Starting VDisplay from sb_cdp: (%s, %s)"
                                    % (xvfb_width, xvfb_height)
                                )
                            xvfb_display.start()

    def __get_configured_pyautogui(self, pyautogui_copy):
        if (
            shared_utils.is_linux()
            and hasattr(pyautogui_copy, "_pyautogui_x11")
            and "DISPLAY" in os.environ.keys()
        ):
            if (
                hasattr(sb_config, "_pyautogui_x11_display")
                and sb_config._pyautogui_x11_display
                and hasattr(pyautogui_copy._pyautogui_x11, "_display")
                and (
                    sb_config._pyautogui_x11_display
                    == pyautogui_copy._pyautogui_x11._display
                )
            ):
                pass
            else:
                import Xlib.display
                pyautogui_copy._pyautogui_x11._display = (
                    Xlib.display.Display(os.environ['DISPLAY'])
                )
                sb_config._pyautogui_x11_display = (
                    pyautogui_copy._pyautogui_x11._display
                )
        return pyautogui_copy

    def gui_press_key(self, key):
        self.__install_pyautogui_if_missing()
        import pyautogui
        pyautogui = self.__get_configured_pyautogui(pyautogui)
        gui_lock = FileLock(constants.MultiBrowser.PYAUTOGUILOCK)
        with gui_lock:
            self.__make_sure_pyautogui_lock_is_writable()
            pyautogui.press(key)
            time.sleep(0.044)
        self.__slow_mode_pause_if_set()
        self.loop.run_until_complete(self.page.sleep(0.025))

    def gui_press_keys(self, keys):
        self.__install_pyautogui_if_missing()
        import pyautogui
        pyautogui = self.__get_configured_pyautogui(pyautogui)
        gui_lock = FileLock(constants.MultiBrowser.PYAUTOGUILOCK)
        with gui_lock:
            self.__make_sure_pyautogui_lock_is_writable()
            for key in keys:
                pyautogui.press(key)
                time.sleep(float(0.0422 + (random.random() / 112.0)))
        self.__slow_mode_pause_if_set()
        self.loop.run_until_complete(self.page.sleep(0.025))

    def gui_write(self, text):
        self.__install_pyautogui_if_missing()
        import pyautogui
        pyautogui = self.__get_configured_pyautogui(pyautogui)
        gui_lock = FileLock(constants.MultiBrowser.PYAUTOGUILOCK)
        with gui_lock:
            self.__make_sure_pyautogui_lock_is_writable()
            pyautogui.write(text)
        self.__slow_mode_pause_if_set()
        self.loop.run_until_complete(self.page.sleep(0.025))

    def __gui_click_x_y(self, x, y, timeframe=0.27, uc_lock=False):
        self.__install_pyautogui_if_missing()
        import pyautogui
        pyautogui = self.__get_configured_pyautogui(pyautogui)
        screen_width, screen_height = pyautogui.size()
        if x < 0 or y < 0 or x > screen_width or y > screen_height:
            raise Exception(
                "PyAutoGUI cannot click on point (%s, %s)"
                " outside screen. (Width: %s, Height: %s)"
                % (x, y, screen_width, screen_height)
            )
        if uc_lock:
            gui_lock = FileLock(constants.MultiBrowser.PYAUTOGUILOCK)
            with gui_lock:  # Prevent issues with multiple processes
                self.__make_sure_pyautogui_lock_is_writable()
                pyautogui.moveTo(x, y, timeframe, pyautogui.easeOutQuad)
                if timeframe >= 0.25:
                    time.sleep(0.056)  # Wait if moving at human-speed
                if "--debug" in sys.argv:
                    print(" <DEBUG> pyautogui.click(%s, %s)" % (x, y))
                pyautogui.click(x=x, y=y)
        else:
            # Called from a method where the gui_lock is already active
            pyautogui.moveTo(x, y, timeframe, pyautogui.easeOutQuad)
            if timeframe >= 0.25:
                time.sleep(0.056)  # Wait if moving at human-speed
            if "--debug" in sys.argv:
                print(" <DEBUG> pyautogui.click(%s, %s)" % (x, y))
            pyautogui.click(x=x, y=y)

    def gui_click_x_y(self, x, y, timeframe=0.27):
        gui_lock = FileLock(constants.MultiBrowser.PYAUTOGUILOCK)
        with gui_lock:  # Prevent issues with multiple processes
            self.__make_sure_pyautogui_lock_is_writable()
            self.__install_pyautogui_if_missing()
            import pyautogui
            pyautogui = self.__get_configured_pyautogui(pyautogui)
            width_ratio = 1.0
            if shared_utils.is_windows():
                window_rect = self.get_window_rect()
                width = window_rect["width"]
                height = window_rect["height"]
                win_x = window_rect["x"]
                win_y = window_rect["y"]
                scr_width = pyautogui.size().width
                win_width = self.evaluate("screen.availWidth;")
                width_ratio = round(float(scr_width) / float(win_width), 2)
                width_ratio += 0.01
                if width_ratio < 0.45 or width_ratio > 2.55:
                    width_ratio = 1.01
                sb_config._saved_width_ratio = width_ratio
                with suppress(Exception):
                    self.get_window()  # If this fails, skip the rest
                    self.minimize()
                    self.__add_light_pause()
                    self.__set_window_rect(win_x, win_y, width, height)
                    self.__add_light_pause()
                x = x * (width_ratio + 0.03)
                y = y * (width_ratio - 0.03)
            self.bring_active_window_to_front()
            self.__gui_click_x_y(x, y, timeframe=timeframe, uc_lock=False)

    def gui_click_element(self, selector, timeframe=0.27):
        self.__slow_mode_pause_if_set()
        x, y = self.get_gui_element_center(selector)
        self.__add_light_pause()
        self.gui_click_x_y(x, y, timeframe=timeframe)
        self.__slow_mode_pause_if_set()
        if not self.__is_using_fast_mode():
            self.loop.run_until_complete(self.page.wait(0.2))

    def gui_click_with_offset(
        self, selector, x, y, timeframe=0.27, center=False
    ):
        """Click an element at an {X,Y}-offset location.
        {0,0} is the top-left corner of the element.
        If center==True, {0,0} becomes the center of the element.
        The timeframe is the time spent moving the mouse."""
        if center:
            px, py = self.get_gui_element_center(selector)
            self.gui_click_x_y(px + x, py + y, timeframe=timeframe)
        else:
            element_rect = self.get_gui_element_rect(selector)
            px = element_rect["x"]
            py = element_rect["y"]
            self.gui_click_x_y(px + x, py + y, timeframe=timeframe)

    def click_with_offset(self, selector, x, y, center=False, scroll=True):
        element = self.find_element(selector)
        if scroll:
            element.scroll_into_view()
        if "--debug" in sys.argv:
            displayed_selector = "`%s`" % selector
            if '"' not in selector:
                displayed_selector = '"%s"' % selector
            elif "'" not in selector:
                displayed_selector = "'%s'" % selector
            print(
                " <DEBUG> sb.click_with_offset(%s, %s, %s, center=%s)"
                % (displayed_selector, x, y, center)
            )
        element.click_with_offset(x=x, y=y, center=center)
        self.__slow_mode_pause_if_set()
        if not self.__is_using_fast_mode():
            self.loop.run_until_complete(self.page.wait(0.2))

    def stop(self):
        """Same as quit()"""
        self.quit()

    def quit(self):
        """Quit the browser in the Pure CDP Mode Sync format."""
        driver = self.driver
        if hasattr(driver, "cdp_base"):
            driver = driver.cdp_base
        if (
            self.driver.config.uses_custom_data_dir
            and shared_utils.is_windows()
        ):
            # Let Windows save the session to a custom use_data_dir
            self.loop.run_until_complete(
                driver.connection.send(mycdp.browser.close())
            )
            time.sleep(0.3)
        driver.quit()

    def _on_a_cf_turnstile_page(self, source=None):
        if not source or len(source) < 400:
            time.sleep(0.2)
            source = self.get_page_source()
        if (
            (
                'data-callback="onCaptchaSuccess"' in source
                and 'title="reCAPTCHA"' not in source
                and 'id="recaptcha-token"' not in source
            )
            or "/challenge-platform/h/b/" in source
            or 'id="challenge-widget-' in source
            or "challenges.cloudf" in source
            or "cf-turnstile-" in source
        ):
            return True
        return False

    def _on_an_incapsula_hcaptcha_page(self, *args, **kwargs):
        self.loop.run_until_complete(self.page.wait(0.1))
        if (
            self.is_element_visible('iframe[src*="_Incapsula_Resource?"]')
            or self.is_element_visible("iframe[data-hcaptcha-widget-id]")
        ):
            return True
        return False

    def _on_a_datadome_slider_page(self, *args, **kwargs):
        self.loop.run_until_complete(self.page.wait(0.05))
        if (
            self.is_element_visible(
                'iframe[src*="/geo.captcha-delivery.com/captcha/"], '
                'iframe[src*="/geo.captcha-delivery.com/interstitial/"]'
            )
        ):
            return True
        return False

    def _on_a_friendly_captcha_page(self, *args, **kwargs):
        self.loop.run_until_complete(self.page.wait(0.05))
        if self.is_element_visible('iframe[data--frc-frame-id]'):
            return True
        return False

    def _on_a_g_recaptcha_page(self, *args, **kwargs):
        time.sleep(0.4)  # reCAPTCHA may need a moment to appear
        self.loop.run_until_complete(self.page.wait(0.1))
        source = self.get_page_source()
        if (
            (
                'id="recaptcha-token"' in source
                or 'title="reCAPTCHA"' in source
            )
            and self.is_element_visible('iframe[title="reCAPTCHA"]')
        ):
            try:
                self.loop.run_until_complete(self.page.wait(0.1))
            except Exception:
                time.sleep(0.1)
            return True
        elif "com/recaptcha/api.js" in source:
            time.sleep(1.2)  # Maybe still loading
            try:
                self.loop.run_until_complete(self.page.wait(0.1))
            except Exception:
                time.sleep(0.1)
            return True
        return False

    def __gui_click_recaptcha(self, use_cdp=False):
        selector = None
        if self.is_element_visible('iframe[title="reCAPTCHA"]'):
            selector = 'iframe[title="reCAPTCHA"]'
        else:
            return False
        time.sleep(0.25)
        self.loop.run_until_complete(self.page.wait(0.1))
        time.sleep(0.25)
        with suppress(Exception):
            element_rect = self.get_element_rect(selector, timeout=0.1)
            e_x = element_rect["x"]
            e_y = element_rect["y"]
            window_rect = self.get_window_rect()
            win_width = window_rect["innerWidth"]
            win_height = window_rect["innerHeight"]
            if (
                e_x > 1040
                and e_y > 640
                and abs(win_width - e_x) < 110
                and abs(win_height - e_y) < 110
            ):
                # Probably the invisible reCAPTCHA in the bottom right corner
                return False
            gui_element_rect = self.get_gui_element_rect(selector, timeout=1)
            gui_e_x = gui_element_rect["x"]
            gui_e_y = gui_element_rect["y"]
            x_offset = 26
            y_offset = 35
            if shared_utils.is_windows():
                x_offset = 29
            x = gui_e_x + x_offset
            y = gui_e_y + y_offset
            sb_config._saved_cf_x_y = (x, y)
            time.sleep(0.08)
            if use_cdp:
                time.sleep(0.03)
                gui_lock = FileLock(constants.MultiBrowser.PYAUTOGUILOCK)
                with gui_lock:  # Prevent issues with multiple processes
                    self.bring_active_window_to_front()
                    time.sleep(0.056)
                    self.click_with_offset(selector, x_offset, y_offset)
                    time.sleep(0.056)
            else:
                self.gui_click_x_y(x, y)
            return True
        return False

    def __gui_slide_datadome_captcha(self):
        iframe = (
            'iframe[src*="/geo.captcha-delivery.com/captcha/"], '
            'iframe[src*="/geo.captcha-delivery.com/interstitial/"]'
        )
        if not self.is_element_visible(iframe):
            return False
        src = self.get_attribute(iframe, "src")
        tab = self.get_active_tab()
        time.sleep(0.05)
        self.open_new_tab(url=src)
        time.sleep(0.42)
        self.loop.run_until_complete(self.page.wait(0.12))
        time.sleep(0.25)
        x1, y1 = self.get_gui_element_center("div.slider")
        x2, y2 = self.get_gui_element_center("div.sliderTarget")
        self.close_active_tab()
        self.switch_to_tab(tab)
        if shared_utils.is_windows():
            time.sleep(0.48)
            self.loop.run_until_complete(self.page.wait(0.1))
        x2 = x2 + 22.5  # Overshoot drop to maximize compatibility
        y1 = y1 + 3
        y2 = y2 + 3
        self.gui_drag_drop_points(x1, y1, x2, y2, timeframe=0.55)
        time.sleep(0.25)
        self.loop.run_until_complete(self.page.wait(0.2))
        time.sleep(0.15)
        return True

    def __cdp_click_incapsula_hcaptcha(self, use_cdp=True):
        selector = "iframe[data-hcaptcha-widget-id]"
        if self.is_element_visible('iframe[src*="_Incapsula_Resource?"]'):
            outer_selector = 'iframe[src*="_Incapsula_Resource?"]'
            element = self.get_nested_element(outer_selector, selector)
            if not element:
                return False
        elif self.is_element_visible(selector):
            element = self.select(selector, timeout=0.1)
            if not element:
                return False
        else:
            return False
        time.sleep(0.05)
        self.loop.run_until_complete(self.page.wait(0.1))
        time.sleep(0.05)
        x_offset = 30
        y_offset = 36
        was_clicked = False
        gui_lock = FileLock(constants.MultiBrowser.PYAUTOGUILOCK)
        with gui_lock:  # Prevent issues with multiple processes
            self.bring_active_window_to_front()
            time.sleep(0.056)
            if "--debug" in sys.argv:
                displayed_selector = "`%s`" % selector
                if '"' not in selector:
                    displayed_selector = '"%s"' % selector
                elif "'" not in selector:
                    displayed_selector = "'%s'" % selector
                print(
                    " <DEBUG> click_with_offset(%s, %s, %s)"
                    % (displayed_selector, x_offset, y_offset)
                )
            with suppress(Exception):
                element.click_with_offset(x_offset, y_offset)
                was_clicked = True
                time.sleep(0.075)
        if was_clicked:
            # Wait a moment for the click to succeed
            time.sleep(0.75)
            self.__slow_mode_pause_if_set()
            self.loop.run_until_complete(self.page.wait(0.1))
            if "--debug" in sys.argv:
                print(" <DEBUG> hCaptcha was clicked!")
            return True
        if "--debug" in sys.argv:
            print(" <DEBUG> hCaptcha was NOT clicked!")
        return False

    def __gui_click_friendly_captcha(self, use_cdp=False):
        selector = 'iframe[data--frc-frame-id]'
        if self.is_element_visible('iframe[data--frc-frame-id]'):
            element = self.select('iframe[data--frc-frame-id]')
        else:
            return False
        time.sleep(0.05)
        self.loop.run_until_complete(self.page.wait(0.1))
        time.sleep(0.05)
        with suppress(Exception):
            element_rect = self.get_element_rect(selector, timeout=0.1)
            e_x = element_rect["x"]
            e_y = element_rect["y"]
            window_rect = self.get_window_rect()
            win_width = window_rect["innerWidth"]
            win_height = window_rect["innerHeight"]
            if (
                e_x > 1040
                and e_y > 640
                and abs(win_width - e_x) < 110
                and abs(win_height - e_y) < 110
            ):
                return False
            gui_element_rect = self.get_gui_element_rect(selector, timeout=1)
            gui_e_x = gui_element_rect["x"]
            gui_e_y = gui_element_rect["y"]
            x_offset = 27
            y_offset = 34
            x = gui_e_x + x_offset
            y = gui_e_y + y_offset
            sb_config._saved_cf_x_y = (x, y)
            time.sleep(0.08)
            if use_cdp:
                time.sleep(0.03)
                gui_lock = FileLock(constants.MultiBrowser.PYAUTOGUILOCK)
                with gui_lock:  # Prevent issues with multiple processes
                    self.bring_active_window_to_front()
                    time.sleep(0.06)
                    element.mouse_move()
                    time.sleep(0.08)
                    self.click_with_offset(selector, x_offset, y_offset)
                    time.sleep(0.08)
                    element.mouse_move()
                    time.sleep(0.25)
                return True
            else:
                self.gui_click_x_y(x, y)
                return True
        return False

    def solve_captcha(self):
        self.__click_captcha(use_cdp=True)

    def click_captcha(self):
        """Same as solve_captcha()"""
        self.__click_captcha(use_cdp=True)

    def gui_click_captcha(self):
        """Use PyAutoGUI to click the CAPTCHA"""
        self.__click_captcha(use_cdp=False)

    def __click_captcha(self, use_cdp=False):
        """Uses PyAutoGUI unless use_cdp == True"""
        time.sleep(0.075)
        self.loop.run_until_complete(self.page.wait(0.1))
        time.sleep(0.025)
        source = self.get_page_source()
        if self._on_a_cf_turnstile_page(source):
            pass
        elif self._on_a_g_recaptcha_page(source):
            result = self.__gui_click_recaptcha(use_cdp)
            return result
        elif self._on_an_incapsula_hcaptcha_page():
            result = self.__cdp_click_incapsula_hcaptcha()
            return result
        elif self._on_a_datadome_slider_page():
            result = self.__gui_slide_datadome_captcha()
            return result
        elif self._on_a_friendly_captcha_page():
            result = self.__gui_click_friendly_captcha(use_cdp)
            return result
        else:
            return False
        selector = None
        if self.is_element_present('[class="cf-turnstile"]'):
            selector = '[class="cf-turnstile"]'
        elif self.is_element_present("#challenge-form div > div"):
            selector = "#challenge-form div > div"
        elif self.is_element_present('[style="display: grid;"] div div'):
            selector = '[style="display: grid;"] div div'
            time.sleep(0.025)
            self.set_attributes(selector, "style", "text-align: left;")
            time.sleep(0.025)
        elif self.is_element_present("[class*=spacer] + div div"):
            selector = '[class*=spacer] + div div'
        elif self.is_element_present(".spacer div:not([class])"):
            selector = ".spacer div:not([class])"
        elif self.is_element_present(
            '[data-testid*="challenge-"] div:not([class])'
        ):
            selector = '[data-testid*="challenge-"] div:not([class])'
        elif self.is_element_present("div#turnstile-widget div:not([class])"):
            selector = "div#turnstile-widget div:not([class])"
        elif self.is_element_present("ngx-turnstile div:not([class])"):
            selector = "ngx-turnstile div:not([class])"
        elif self.is_element_present(
            'form div:not([class]):has(input[name*="cf-turn"])'
        ):
            selector = 'form div:not([class]):has(input[name*="cf-turn"])'
        elif self.is_element_present("body > div#check > div:not([class])"):
            selector = "body > div#check > div:not([class])"
        elif self.is_element_present(".cf-turnstile-wrapper"):
            selector = ".cf-turnstile-wrapper"
        elif self.is_element_present('[id*="turnstile"] div:not([class])'):
            selector = '[id*="turnstile"] div:not([class])'
        elif self.is_element_present('[class*="turnstile"] div:not([class])'):
            selector = '[class*="turnstile"] div:not([class])'
        elif self.is_element_present("iframe[data-hcaptcha-widget-id]"):
            selector = "iframe[data-hcaptcha-widget-id]"
        elif self.is_element_present('[data-callback="onCaptchaSuccess"]'):
            selector = '[data-callback="onCaptchaSuccess"]'
        elif self.is_element_present('[class*="captcha"] div:not([class])'):
            selector = '[class*="captcha"] div:not([class])'
        elif self.is_element_present("form div:not(:has(*))"):
            selector = "form div:not(:has(*))"
        elif self.is_element_present(
            "div:not([class]):not([id]):not([aria-label]) > "
            "div:not([class]):not([id]):not([aria-label])"
        ):
            selector = (
                "div:not([class]):not([id]):not([aria-label]) > "
                "div:not([class]):not([id]):not([aria-label])"
            )
        else:
            return False
        if not selector:
            return False
        if (
            self.is_element_present("form")
            and (
                self.is_element_present('form[class*="center"]')
                or self.is_element_present('form[class*="right"]')
                or self.is_element_present('form div[class*="center"]')
                or self.is_element_present('form div[class*="right"]')
            )
        ):
            script = (
                """var $elements = document.querySelectorAll(
                'form[class], form div[class]');
                var index = 0, length = $elements.length;
                for(; index < length; index++){
                the_class = $elements[index].getAttribute('class');
                new_class = the_class.replaceAll('center', 'left');
                new_class = new_class.replaceAll('right', 'left');
                $elements[index].setAttribute('class', new_class);}"""
            )
            with suppress(Exception):
                self.loop.run_until_complete(self.page.evaluate(script))
                self.loop.run_until_complete(self.page.wait(0.1))
        elif (
            self.is_element_present("form")
            and (
                self.is_element_present('form div[style*="center"]')
                or self.is_element_present('form div[style*="right"]')
            )
        ):
            script = (
                """var $elements = document.querySelectorAll(
                'form[style], form div[style]');
                var index = 0, length = $elements.length;
                for(; index < length; index++){
                the_style = $elements[index].getAttribute('style');
                new_style = the_style.replaceAll('center', 'left');
                new_style = new_style.replaceAll('right', 'left');
                $elements[index].setAttribute('style', new_style);}"""
            )
            with suppress(Exception):
                self.loop.run_until_complete(self.page.evaluate(script))
                self.loop.run_until_complete(self.page.wait(0.1))
        elif (
            self.is_element_present(
                'form [id*="turnstile"] div:not([class])'
            )
            or self.is_element_present(
                'form [class*="turnstile"] div:not([class])'
            )
        ):
            script = (
                """var $elements = document.querySelectorAll(
                'form [id*="turnstile"]');
                var index = 0, length = $elements.length;
                for(; index < length; index++){
                $elements[index].setAttribute('align', 'left');}
                var $elements = document.querySelectorAll(
                'form [class*="turnstile"]');
                var index = 0, length = $elements.length;
                for(; index < length; index++){
                $elements[index].setAttribute('align', 'left');}"""
            )
            with suppress(Exception):
                self.loop.run_until_complete(self.page.evaluate(script))
                self.loop.run_until_complete(self.page.wait(0.1))
        elif (
            self.is_element_present(
                '[style*="text-align: center;"] div:not([class])'
            )
        ):
            script = (
                """var $elements = document.querySelectorAll(
                '[style*="text-align: center;"]');
                var index = 0, length = $elements.length;
                for(; index < length; index++){
                the_style = $elements[index].getAttribute('style');
                new_style = the_style.replaceAll('center', 'left');
                $elements[index].setAttribute('style', new_style);}"""
            )
            with suppress(Exception):
                self.loop.run_until_complete(self.page.evaluate(script))
                self.loop.run_until_complete(self.page.wait(0.1))
        with suppress(Exception):
            time.sleep(0.05)
            element_rect = self.get_gui_element_rect(selector, timeout=1)
            e_x = element_rect["x"]
            e_y = element_rect["y"]
            x_offset = 25
            y_offset = 32
            if shared_utils.is_windows():
                x_offset = 27
                y_offset = 29
            x = e_x + x_offset
            y = e_y + y_offset
            sb_config._saved_cf_x_y = (x, y)
            time.sleep(0.05)
            if hasattr(sb_config, "_cdp_proxy") and sb_config._cdp_proxy:
                time.sleep(0.22)  # CAPTCHA may load slower with proxy
            if use_cdp:
                time.sleep(0.03)
                gui_lock = FileLock(constants.MultiBrowser.PYAUTOGUILOCK)
                with gui_lock:  # Prevent issues with multiple processes
                    self.bring_active_window_to_front()
                    time.sleep(0.05)
                    self.click_with_offset(selector, x_offset, y_offset)
                    time.sleep(0.05)
            else:
                self.gui_click_x_y(x, y)
            return True
        return False

    def __gui_drag_drop(self, x1, y1, x2, y2, timeframe=0.27, uc_lock=False):
        self.__install_pyautogui_if_missing()
        import pyautogui
        pyautogui = self.__get_configured_pyautogui(pyautogui)
        screen_width, screen_height = pyautogui.size()
        if x1 < 0 or y1 < 0 or x1 > screen_width or y1 > screen_height:
            raise Exception(
                "PyAutoGUI cannot drag-drop from point (%s, %s)"
                " outside screen. (Width: %s, Height: %s)"
                % (x1, y1, screen_width, screen_height)
            )
        if x2 < 0 or y2 < 0 or x2 > screen_width or y2 > screen_height:
            raise Exception(
                "PyAutoGUI cannot drag-drop to point (%s, %s)"
                " outside screen. (Width: %s, Height: %s)"
                % (x2, y2, screen_width, screen_height)
            )
        if uc_lock:
            gui_lock = FileLock(constants.MultiBrowser.PYAUTOGUILOCK)
            with gui_lock:  # Prevent issues with multiple processes
                if "--debug" in sys.argv:
                    print(" <DEBUG> pyautogui.moveTo(%s, %s)" % (x1, y1))
                pyautogui.moveTo(x1, y1, 0.25, pyautogui.easeOutQuad)
                self.__add_light_pause()
                if "--debug" in sys.argv:
                    print(" <DEBUG> pyautogui.dragTo(%s, %s)" % (x2, y2))
                pyautogui.dragTo(x2, y2, button="left", duration=timeframe)
        else:
            # Called from a method where the gui_lock is already active
            if "--debug" in sys.argv:
                print(" <DEBUG> pyautogui.moveTo(%s, %s)" % (x1, y1))
            pyautogui.moveTo(x1, y1, 0.25, pyautogui.easeOutQuad)
            self.__add_light_pause()
            if "--debug" in sys.argv:
                print(" <DEBUG> pyautogui.dragTo(%s, %s)" % (x2, y2))
            pyautogui.dragTo(x2, y2, button="left", duration=timeframe)

    def gui_drag_drop_points(self, x1, y1, x2, y2, timeframe=0.35):
        """Use PyAutoGUI to drag-and-drop from one point to another.
        Can simulate click-and-hold when using the same point twice."""
        gui_lock = FileLock(constants.MultiBrowser.PYAUTOGUILOCK)
        with gui_lock:  # Prevent issues with multiple processes
            self.__install_pyautogui_if_missing()
            import pyautogui
            pyautogui = self.__get_configured_pyautogui(pyautogui)
            width_ratio = 1.0
            if shared_utils.is_windows():
                window_rect = self.get_window_rect()
                width = window_rect["width"]
                height = window_rect["height"]
                win_x = window_rect["x"]
                win_y = window_rect["y"]
                scr_width = pyautogui.size().width
                win_width = self.evaluate("screen.availWidth;")
                width_ratio = round(float(scr_width) / float(win_width), 2)
                width_ratio += 0.01
                if width_ratio < 0.45 or width_ratio > 2.55:
                    width_ratio = 1.01
                sb_config._saved_width_ratio = width_ratio
                with suppress(Exception):
                    self.get_window()  # If this fails, skip the rest
                    self.minimize()
                    self.__add_light_pause()
                    self.__set_window_rect(win_x, win_y, width, height)
                    self.__add_light_pause()
                x1 = x1 * width_ratio
                y1 = y1 * (width_ratio - 0.02)
                x2 = x2 * width_ratio
                y2 = y2 * (width_ratio - 0.02)
            self.bring_active_window_to_front()
            self.__gui_drag_drop(
                x1, y1, x2, y2, timeframe=timeframe, uc_lock=False
            )
        self.__slow_mode_pause_if_set()
        if not self.__is_using_fast_mode():
            self.loop.run_until_complete(self.page.wait(0.2))

    def gui_drag_and_drop(self, drag_selector, drop_selector, timeframe=0.35):
        """Use PyAutoGUI to drag-and-drop from one selector to another.
        Can simulate click-and-hold when using the same selector twice."""
        self.__slow_mode_pause_if_set()
        self.bring_active_window_to_front()
        x1, y1 = self.get_gui_element_center(drag_selector)
        self.__add_light_pause()
        x2, y2 = self.get_gui_element_center(drop_selector)
        self.__add_light_pause()
        self.gui_drag_drop_points(x1, y1, x2, y2, timeframe=timeframe)

    def gui_click_and_hold(self, selector, timeframe=0.35):
        """Use PyAutoGUI to click-and-hold a selector."""
        self.__slow_mode_pause_if_set()
        self.bring_active_window_to_front()
        x, y = self.get_gui_element_center(selector)
        self.__add_light_pause()
        self.gui_drag_drop_points(x, y, x, y, timeframe=timeframe)

    def gui_move_to_element(self, selector, timeframe=0.27):
        """Same as gui_hover_element()"""
        return self.gui_hover_element(selector, timeframe=timeframe)

    def __gui_hover_x_y(self, x, y, timeframe=0.27, uc_lock=False):
        self.__install_pyautogui_if_missing()
        import pyautogui
        pyautogui = self.__get_configured_pyautogui(pyautogui)
        screen_width, screen_height = pyautogui.size()
        if x < 0 or y < 0 or x > screen_width or y > screen_height:
            raise Exception(
                "PyAutoGUI cannot hover on point (%s, %s)"
                " outside screen. (Width: %s, Height: %s)"
                % (x, y, screen_width, screen_height)
            )
        if uc_lock:
            gui_lock = FileLock(constants.MultiBrowser.PYAUTOGUILOCK)
            with gui_lock:  # Prevent issues with multiple processes
                if "--debug" in sys.argv:
                    print(" <DEBUG> pyautogui.moveTo(%s, %s)" % (x, y))
                pyautogui.moveTo(x, y, timeframe, pyautogui.easeOutQuad)
                time.sleep(0.056)
        else:
            # Called from a method where the gui_lock is already active
            if "--debug" in sys.argv:
                print(" <DEBUG> pyautogui.moveTo(%s, %s)" % (x, y))
            pyautogui.moveTo(x, y, timeframe, pyautogui.easeOutQuad)
            time.sleep(0.056)

    def gui_hover_x_y(self, x, y, timeframe=0.27):
        gui_lock = FileLock(constants.MultiBrowser.PYAUTOGUILOCK)
        with gui_lock:  # Prevent issues with multiple processes
            self.__install_pyautogui_if_missing()
            import pyautogui
            pyautogui = self.__get_configured_pyautogui(pyautogui)
            width_ratio = 1.0
            if (
                shared_utils.is_windows()
                and (
                    not hasattr(sb_config, "_saved_width_ratio")
                    or not sb_config._saved_width_ratio
                )
            ):
                window_rect = self.get_window_rect()
                width = window_rect["width"]
                height = window_rect["height"]
                win_x = window_rect["x"]
                win_y = window_rect["y"]
                if (
                    hasattr(sb_config, "_saved_width_ratio")
                    and sb_config._saved_width_ratio
                ):
                    width_ratio = sb_config._saved_width_ratio
                else:
                    scr_width = pyautogui.size().width
                    win_width = self.evaluate("screen.availWidth;")
                    width_ratio = round(float(scr_width) / float(win_width), 2)
                    width_ratio += 0.01
                    if width_ratio < 0.45 or width_ratio > 2.55:
                        width_ratio = 1.01
                    sb_config._saved_width_ratio = width_ratio
                with suppress(Exception):
                    self.__set_window_rect(win_x, win_y, width, height)
                self.__add_light_pause()
                self.bring_active_window_to_front()
            elif (
                shared_utils.is_windows()
                and hasattr(sb_config, "_saved_width_ratio")
                and sb_config._saved_width_ratio
            ):
                width_ratio = sb_config._saved_width_ratio
                self.bring_active_window_to_front()
            if shared_utils.is_windows():
                x = x * width_ratio
                y = y * width_ratio
                self.__gui_hover_x_y(x, y, timeframe=timeframe, uc_lock=False)
                return
            self.bring_active_window_to_front()
            self.__gui_hover_x_y(x, y, timeframe=timeframe, uc_lock=False)

    def gui_hover_element(self, selector, timeframe=0.27):
        try:
            self.__verify_pyautogui_has_a_headed_browser()
        except Exception:
            self.hover_element(selector, timeframe=timeframe)
            return
        self.__slow_mode_pause_if_set()
        element_rect = self.get_gui_element_rect(selector)
        width = element_rect["width"]
        height = element_rect["height"]
        if width > 0 and height > 0:
            x, y = self.get_gui_element_center(selector)
            self.bring_active_window_to_front()
            self.__gui_hover_x_y(x, y, timeframe=timeframe, uc_lock=False)
            self.__slow_mode_pause_if_set()
        self.loop.run_until_complete(self.page.wait(0.1))

    def hover_element(self, selector, timeframe=0.27, timeout=None):
        if not timeout:
            timeout = settings.SMALL_TIMEOUT
        element = self.select(selector, timeout=timeout)
        gui_lock = FileLock(constants.MultiBrowser.PYAUTOGUILOCK)
        with gui_lock:
            self.bring_active_window_to_front()
            time.sleep(0.02)
            element.mouse_move()
            time.sleep(timeframe)

    def hover_and_click(self, hover_selector, click_selector, timeout=None):
        if not timeout:
            timeout = settings.SMALL_TIMEOUT
        if getattr(sb_config, "_cdp_mobile_mode", None):
            self.select(click_selector, timeout=timeout).click()
            return
        hover_element = self.select(hover_selector, timeout=timeout)
        gui_lock = FileLock(constants.MultiBrowser.PYAUTOGUILOCK)
        with gui_lock:
            self.bring_active_window_to_front()
            time.sleep(0.02)
            hover_element.mouse_move()
            time.sleep(0.25)
            try:
                self.click(click_selector, timeout=0.5)
            except Exception:
                self.select(click_selector, timeout=2).click()

    def gui_hover_and_click(self, hover_selector, click_selector):
        if getattr(sb_config, "_cdp_mobile_mode", None):
            self.select(click_selector).click()
            return
        gui_lock = FileLock(constants.MultiBrowser.PYAUTOGUILOCK)
        with gui_lock:
            self.__make_sure_pyautogui_lock_is_writable()
            self.bring_active_window_to_front()
            self.gui_hover_element(hover_selector)
            time.sleep(0.15)
            self.gui_hover_element(click_selector)
            self.click(click_selector)

    def internalize_links(self):
        """All `target="_blank"` links become `target="_self"`.
        This prevents those links from opening in a new tab."""
        self.set_attributes('[target="_blank"]', "target", "_self")

    def is_checked(self, selector):
        """Return True if checkbox (or radio button) is checked."""
        selector = self.__convert_to_css_if_xpath(selector)
        self.find_element(selector, timeout=settings.SMALL_TIMEOUT)
        return bool(self.get_element_attribute(selector, "checked"))

    def is_selected(self, selector):
        selector = self.__convert_to_css_if_xpath(selector)
        return self.is_checked(selector)

    def check_if_unchecked(self, selector):
        selector = self.__convert_to_css_if_xpath(selector)
        if not self.is_checked(selector):
            self.click(selector)

    def select_if_unselected(self, selector):
        selector = self.__convert_to_css_if_xpath(selector)
        self.check_if_unchecked(selector)

    def uncheck_if_checked(self, selector):
        selector = self.__convert_to_css_if_xpath(selector)
        if self.is_checked(selector):
            self.click(selector)

    def unselect_if_selected(self, selector):
        selector = self.__convert_to_css_if_xpath(selector)
        self.uncheck_if_checked(selector)

    def is_element_present(self, selector):
        try:
            self.select(selector, timeout=0.01)
            return True
        except Exception:
            return False

    def is_element_visible(self, selector):
        selector = self.__convert_to_css_if_xpath(selector)
        element = None
        if ":contains(" not in selector:
            try:
                element = self.select(selector, timeout=0.01)
            except Exception:
                return False
            if not element:
                return False
            try:
                position = element.get_position()
                return (position.width != 0 or position.height != 0)
            except Exception:
                return False
        else:
            with suppress(Exception):
                tag_name = selector.split(":contains(")[0].split(" ")[-1]
                text = selector.split(":contains(")[1].split(")")[0][1:-1]
                self.loop.run_until_complete(
                    self.page.select(tag_name, timeout=0.1)
                )
                self.loop.run_until_complete(self.page.find(text, timeout=0.1))
                return True
            return False

    def is_text_visible(self, text, selector="body"):
        selector = self.__convert_to_css_if_xpath(selector)
        text = text.strip()
        element = None
        try:
            element = self.find_element(selector, timeout=0.1)
        except Exception:
            return False
        with suppress(Exception):
            if text in element.text_all:
                return True
        return False

    def is_exact_text_visible(self, text, selector="body"):
        selector = self.__convert_to_css_if_xpath(selector)
        text = text.strip()
        element = None
        try:
            element = self.find_element(selector, timeout=0.1)
        except Exception:
            return False
        with suppress(Exception):
            if text == element.text_all.strip():
                return True
        return False

    def wait_for_text(self, text, selector="body", timeout=None):
        if not timeout:
            timeout = settings.SMALL_TIMEOUT
        start_ms = time.time() * 1000.0
        stop_ms = start_ms + (timeout * 1000.0)
        text = text.strip()
        element = None
        failure = False
        message = ""
        try:
            element = self.find_element(selector, timeout=timeout)
        except Exception:
            failure = True
            plural = "s"
            if timeout == 1:
                plural = ""
            msg = "\n Element {%s} was not found after %s second%s!"
            message = msg % (selector, timeout, plural)
        if failure:
            raise Exception(message)
        for i in range(int(timeout * 10)):
            with suppress(Exception):
                element = self.find_element(selector, timeout=0.1)
            if text in element.text_all:
                return True
            now_ms = time.time() * 1000.0
            if now_ms >= stop_ms:
                break
            time.sleep(0.1)
        message = (
            "Expected text substring {%s} for {%s} was not found!\n"
            " (Actual text was {%s})"
            % (text, selector, element.text_all)
        )
        raise Exception(message)

    def wait_for_text_not_visible(self, text, selector="body", timeout=None):
        if not timeout:
            timeout = settings.SMALL_TIMEOUT
        text = text.strip()
        start_ms = time.time() * 1000.0
        stop_ms = start_ms + (timeout * 1000.0)
        for i in range(int(timeout * 10)):
            if not self.is_text_visible(text, selector):
                return True
            now_ms = time.time() * 1000.0
            if now_ms >= stop_ms:
                break
            time.sleep(0.1)
        plural = "s"
        if timeout == 1:
            plural = ""
        raise Exception(
            "Text {%s} in {%s} was still visible after %s second%s!"
            % (text, selector, timeout, plural)
        )

    def wait_for_element_present(self, selector, timeout=None):
        if not timeout:
            timeout = settings.SMALL_TIMEOUT
        failure = False
        message = ""
        try:
            self.select(selector, timeout=timeout)
        except Exception:
            failure = True
            plural = "s"
            if timeout == 1:
                plural = ""
            msg = "\n Element {%s} was not found after %s second%s!"
            message = msg % (selector, timeout, plural)
        if failure:
            raise Exception(message)
        return self.select(selector)

    def wait_for_element_visible(self, selector, timeout=None):
        if not timeout:
            timeout = settings.SMALL_TIMEOUT
        failure = False
        message = ""
        try:
            self.select(selector, timeout=timeout)
        except Exception:
            failure = True
            plural = "s"
            if timeout == 1:
                plural = ""
            msg = "\n Element {%s} was not found after %s second%s!"
            message = msg % (selector, timeout, plural)
        if failure:
            raise Exception(message)
        for i in range(30):
            if self.is_element_visible(selector):
                return self.select(selector)
            time.sleep(0.1)
        raise Exception("Element {%s} was not visible!" % selector)

    def wait_for_element(self, selector, **kwargs):
        """Same as wait_for_element_visible()"""
        return self.wait_for_element_visible(selector, **kwargs)

    def wait_for_element_not_visible(self, selector, timeout=None):
        """Wait for element to not be visible on page. (May still be in DOM)"""
        if not timeout:
            timeout = settings.SMALL_TIMEOUT
        start_ms = time.time() * 1000.0
        stop_ms = start_ms + (timeout * 1000.0)
        for i in range(int(timeout * 10)):
            if not self.is_element_present(selector):
                return True
            elif not self.is_element_visible(selector):
                return True
            now_ms = time.time() * 1000.0
            if now_ms >= stop_ms:
                break
            time.sleep(0.1)
        plural = "s"
        if timeout == 1:
            plural = ""
        raise Exception(
            "Element {%s} was still visible after %s second%s!"
            % (selector, timeout, plural)
        )

    def wait_for_element_absent(self, selector, timeout=None):
        """Wait for element to not be present in the DOM."""
        if not timeout:
            timeout = settings.SMALL_TIMEOUT
        start_ms = time.time() * 1000.0
        stop_ms = start_ms + (timeout * 1000.0)
        for i in range(int(timeout * 10)):
            if not self.is_element_present(selector):
                return True
            now_ms = time.time() * 1000.0
            if now_ms >= stop_ms:
                break
            time.sleep(0.1)
        plural = "s"
        if timeout == 1:
            plural = ""
        raise Exception(
            "Element {%s} was still present after %s second%s!"
            % (selector, timeout, plural)
        )

    def wait_for_any_of_elements_visible(self, *args, **kwargs):
        """Waits for at least one of the elements to be visible.
        Returns the first element that is found.
        The input is a list of elements. (Should be CSS selectors)
        Optional kwargs include: "timeout" (used by all selectors).
        Raises an exception if no elements are visible by the timeout.
        Examples:
            sb.cdp.wait_for_any_of_elements_visible("h1", "h2", "h3")
            OR
            sb.cdp.wait_for_any_of_elements_visible(["h1", "h2", "h3"]) """
        selectors = []
        timeout = None
        for kwarg in kwargs:
            if kwarg == "timeout":
                timeout = kwargs["timeout"]
            elif kwarg == "by":
                pass  # Autodetected
            elif kwarg == "selector" or kwarg == "selectors":
                selector = kwargs[kwarg]
                if isinstance(selector, str):
                    selectors.append(selector)
                elif isinstance(selector, list):
                    selectors_list = selector
                    for selector in selectors_list:
                        if isinstance(selector, str):
                            selectors.append(selector)
            else:
                raise Exception('Unknown kwarg: "%s"!' % kwarg)
        if not timeout:
            timeout = settings.SMALL_TIMEOUT
        for arg in args:
            if isinstance(arg, list):
                for selector in arg:
                    if isinstance(selector, str):
                        selectors.append(selector)
            elif isinstance(arg, str):
                selectors.append(arg)
        if not selectors:
            raise Exception("The selectors list was empty!")
        start_ms = time.time() * 1000.0
        stop_ms = start_ms + (timeout * 1000.0)
        any_present = False
        for i in range(int(timeout * 10)):
            for selector in selectors:
                if self.is_element_visible(selector):
                    return self.select(selector)
                if self.is_element_present(selector):
                    any_present = True
            now_ms = time.time() * 1000.0
            if now_ms >= stop_ms:
                break
            time.sleep(0.1)
        plural = "s"
        if timeout == 1:
            plural = ""
        if not any_present:
            # None of the elements exist in the HTML
            raise Exception(
                "None of the elements {%s} were present after %s second%s!" % (
                    str(selectors),
                    timeout,
                    plural,
                )
            )
        raise Exception(
            "None of the elements %s were visible after %s second%s!" % (
                str(selectors),
                timeout,
                plural,
            )
        )

    def wait_for_any_of_elements_present(self, *args, **kwargs):
        """Waits for at least one of the elements to be present.
        Visibility not required, but element must be in the DOM.
        Returns the first element that is found.
        The input is a list of elements. (Should be CSS selectors)
        Optional kwargs include: "timeout" (used by all selectors).
        Raises an exception if no elements are present by the timeout.
        Examples:
            self.wait_for_any_of_elements_present("style", "script")
            OR
            self.wait_for_any_of_elements_present(["style", "script"]) """
        selectors = []
        timeout = None
        for kwarg in kwargs:
            if kwarg == "timeout":
                timeout = kwargs["timeout"]
            elif kwarg == "by":
                pass  # Autodetected
            elif kwarg == "selector" or kwarg == "selectors":
                selector = kwargs[kwarg]
                if isinstance(selector, str):
                    selectors.append(selector)
                elif isinstance(selector, list):
                    selectors_list = selector
                    for selector in selectors_list:
                        if isinstance(selector, str):
                            selectors.append(selector)
            else:
                raise Exception('Unknown kwarg: "%s"!' % kwarg)
        if not timeout:
            timeout = settings.SMALL_TIMEOUT
        for arg in args:
            if isinstance(arg, list):
                for selector in arg:
                    if isinstance(selector, str):
                        selectors.append(selector)
            elif isinstance(arg, str):
                selectors.append(arg)
        if not selectors:
            raise Exception("The selectors list was empty!")
        start_ms = time.time() * 1000.0
        stop_ms = start_ms + (timeout * 1000.0)
        for i in range(int(timeout * 10)):
            for selector in selectors:
                if self.is_element_present(selector):
                    return self.select(selector)
            now_ms = time.time() * 1000.0
            if now_ms >= stop_ms:
                break
            time.sleep(0.1)
        plural = "s"
        if timeout == 1:
            plural = ""
        # None of the elements exist in the HTML
        raise Exception(
            "None of the elements %s were present after %s second%s!" % (
                str(selectors),
                timeout,
                plural,
            )
        )

    def assert_any_of_elements_visible(self, *args, **kwargs):
        """Like wait_for_any_of_elements_visible(), but returns nothing."""
        self.wait_for_any_of_elements_visible(*args, **kwargs)
        return True

    def assert_any_of_elements_present(self, *args, **kwargs):
        """Like wait_for_any_of_elements_present(), but returns nothing."""
        self.wait_for_any_of_elements_present(*args, **kwargs)
        return True

    def assert_element(self, selector, timeout=None):
        """Same as assert_element_visible()"""
        self.assert_element_visible(selector, timeout=timeout)
        return True

    def assert_element_visible(self, selector, timeout=None):
        """Same as assert_element()"""
        if not timeout:
            timeout = settings.SMALL_TIMEOUT
        failure = False
        message = ""
        try:
            self.select(selector, timeout=timeout)
        except Exception:
            failure = True
            plural = "s"
            if timeout == 1:
                plural = ""
            msg = "\n Element {%s} was not found after %s second%s!"
            message = msg % (selector, timeout, plural)
        if failure:
            raise Exception(message)
        for i in range(30):
            if self.is_element_visible(selector):
                return True
            time.sleep(0.1)
        raise Exception("Element {%s} was not visible!" % selector)

    def assert_element_present(self, selector, timeout=None):
        """Assert element is present in the DOM. (Visibility NOT required)"""
        if not timeout:
            timeout = settings.SMALL_TIMEOUT
        failure = False
        message = ""
        try:
            self.select(selector, timeout=timeout)
        except Exception:
            failure = True
            plural = "s"
            if timeout == 1:
                plural = ""
            msg = "\n Element {%s} was not found after %s second%s!"
            message = msg % (selector, timeout, plural)
        if failure:
            raise Exception(message)
        return True

    def assert_element_absent(self, selector, timeout=None):
        """Assert element is not present in the DOM."""
        self.wait_for_element_absent(selector, timeout=timeout)
        return True

    def assert_element_not_visible(self, selector, timeout=None):
        """Assert element is not visible on page. (May still be in DOM)"""
        self.wait_for_element_not_visible(selector, timeout=timeout)
        return True

    def assert_element_attribute(self, selector, attribute, value=None):
        attributes = self.get_element_attributes(selector)
        if attribute not in attributes:
            raise Exception(
                "Attribute {%s} was not found in element {%s}!"
                % (attribute, selector)
            )
        if value and attributes[attribute] != value:
            raise Exception(
                "Expected value {%s} of attribute {%s} "
                "was not found in element {%s}! "
                "(Actual value was {%s})"
                % (value, attribute, selector, attributes[attribute])
            )
        return True

    def assert_title(self, title):
        expected = title.strip()
        actual = self.get_title().strip()
        error = (
            "Expected page title [%s] does not match the actual title [%s]!"
        )
        if expected != actual:
            time.sleep(1.5)
            actual = self.get_title().strip()
            if expected != actual:
                raise Exception(error % (expected, actual))
        return True

    def assert_title_contains(self, substring):
        expected = substring.strip()
        actual = self.get_title().strip()
        error = (
            "Expected title substring [%s] does not appear "
            "in the actual page title [%s]!"
        )
        if expected not in actual:
            time.sleep(1.5)
            actual = self.get_title().strip()
            if expected not in actual:
                raise Exception(error % (expected, actual))
        return True

    def assert_url(self, url):
        expected = url.strip()
        actual = self.get_current_url().strip()
        error = "Expected URL [%s] does not match the actual URL [%s]!"
        if expected != actual:
            time.sleep(1.5)
            actual = self.get_current_url().strip()
            if expected != actual:
                raise Exception(error % (expected, actual))
        return True

    def assert_url_contains(self, substring):
        expected = substring.strip()
        actual = self.get_current_url().strip()
        error = (
            "Expected URL substring [%s] does not appear "
            "in the full URL [%s]!"
        )
        if expected not in actual:
            time.sleep(1.5)
            actual = self.get_current_url().strip()
            if expected not in actual:
                raise Exception(error % (expected, actual))
        return True

    def assert_text(self, text, selector="body", timeout=None):
        """Same as wait_for_text()"""
        self.wait_for_text(text, selector=selector, timeout=timeout)
        return True

    def assert_exact_text(self, text, selector="body", timeout=None):
        if not timeout:
            timeout = settings.SMALL_TIMEOUT
        start_ms = time.time() * 1000.0
        stop_ms = start_ms + (timeout * 1000.0)
        text = text.strip()
        element = None
        failure = False
        message = ""
        try:
            element = self.select(selector, timeout=timeout)
        except Exception:
            failure = True
            plural = "s"
            if timeout == 1:
                plural = ""
            msg = "\n Element {%s} was not found after %s second%s!"
            message = msg % (selector, timeout, plural)
        if failure:
            raise Exception(message)
        for i in range(int(timeout * 10)):
            with suppress(Exception):
                element = self.select(selector, timeout=0.1)
            if (
                self.is_element_visible(selector)
                and text.strip() == element.text_all.strip()
            ):
                return True
            now_ms = time.time() * 1000.0
            if now_ms >= stop_ms:
                break
            time.sleep(0.1)
        message = (
            "Expected exact text {%s} for {%s} was not found! "
            "(Actual text was {%s})"
            % (text, selector, element.text_all)
        )
        raise Exception(message)

    def assert_text_not_visible(self, text, selector="body", timeout=None):
        """Raises an exception if the text is still visible after timeout."""
        self.wait_for_text_not_visible(
            text, selector=selector, timeout=timeout
        )
        return True

    def assert_true(self, expression, msg=None):
        if not expression:
            if not msg:
                raise AssertionError("%s is not true." % expression)
            else:
                raise AssertionError(
                    "%s is not true. (%s)" % (expression, msg)
                )
        return True

    def assert_false(self, expression, msg=None):
        if expression:
            if not msg:
                raise AssertionError("%s is not false." % expression)
            else:
                raise AssertionError(
                    "%s is not false. (%s)" % (expression, msg)
                )
        return True

    def assert_equal(self, first, second, msg=None):
        if first != second:
            if not msg:
                raise AssertionError(
                    "%s is not equal to %s." % (first, second)
                )
            else:
                raise AssertionError(
                    "%s is not equal to %s. (%s)" % (first, second, msg))
        return True

    def assert_not_equal(self, first, second, msg=None):
        if first == second:
            if not msg:
                raise AssertionError("%s is equal to %s." % (first, second))
            else:
                raise AssertionError(
                    "%s is equal to %s. (%s)" % (first, second, msg)
                )
        return True

    def assert_in(self, first, second, msg=None):
        if first not in second:
            if not msg:
                raise AssertionError("%s is not in %s." % (first, second))
            else:
                raise AssertionError(
                    "%s is not in %s. (%s)" % (first, second, msg)
                )
        return True

    def assert_not_in(self, first, second, msg=None):
        if first in second:
            if not msg:
                raise AssertionError("%s is in %s." % (first, second))
            else:
                raise AssertionError(
                    "%s is in %s. (%s)" % (first, second, msg)
                )
        return True

    def js_scroll_into_view(self, selector):
        css_selector = self.__convert_to_css_if_xpath(selector)
        css_selector = re.escape(css_selector)  # Add "\\" to special chars
        css_selector = js_utils.escape_quotes_if_needed(css_selector)
        js_code = (
            "document.querySelector('%s')?.scrollIntoView();"
            % css_selector
        )
        with suppress(Exception):
            self.loop.run_until_complete(self.page.evaluate(js_code))

    def scroll_into_view(self, selector, timeout=None):
        if not timeout:
            timeout = settings.SMALL_TIMEOUT
        self.find_element(selector, timeout=timeout).scroll_into_view()
        if not self.__is_using_fast_mode():
            self.loop.run_until_complete(self.page.wait(0.05))

    def scroll_to_y(self, y):
        y = int(y)
        js_code = "window.scrollTo(0, %s);" % y
        with suppress(Exception):
            self.loop.run_until_complete(self.page.evaluate(js_code))
            if not self.__is_using_fast_mode():
                self.loop.run_until_complete(self.page.wait(0.05))

    def scroll_by_y(self, y):
        y = int(y)
        js_code = "window.scrollBy(0, %s);" % y
        with suppress(Exception):
            self.loop.run_until_complete(self.page.evaluate(js_code))
            if not self.__is_using_fast_mode():
                self.loop.run_until_complete(self.page.wait(0.05))

    def scroll_to_top(self):
        js_code = "window.scrollTo(0, 0);"
        with suppress(Exception):
            self.loop.run_until_complete(self.page.evaluate(js_code))
            if not self.__is_using_fast_mode():
                self.loop.run_until_complete(self.page.wait(0.05))

    def scroll_to_bottom(self):
        js_code = "window.scrollTo(0, 10000);"
        with suppress(Exception):
            self.loop.run_until_complete(self.page.evaluate(js_code))
            if not self.__is_using_fast_mode():
                self.loop.run_until_complete(self.page.wait(0.05))

    def scroll_up(self, amount=25):
        """Scrolls up as a percentage of the page."""
        try:
            self.loop.run_until_complete(self.page.scroll_up(amount))
        except Exception:
            amount = self.get_window_size()["height"] * amount / 100
            self.execute_script("window.scrollBy(0, -%s);" % amount)
        if not self.__is_using_fast_mode():
            self.loop.run_until_complete(self.page.wait(0.05))

    def scroll_down(self, amount=25):
        """Scrolls down as a percentage of the page."""
        try:
            self.loop.run_until_complete(self.page.scroll_down(amount))
        except Exception:
            amount = self.get_window_size()["height"] * amount / 100
            self.execute_script("window.scrollBy(0, %s);" % amount)
        if not self.__is_using_fast_mode():
            self.loop.run_until_complete(self.page.wait(0.05))

    def save_page_source(self, name, folder=None):
        from seleniumbase.core import log_helper
        if not name.endswith(".html"):
            name = name + ".html"
        if folder:
            abs_path = os.path.abspath(".")
            file_path = os.path.join(abs_path, folder)
            if not os.path.exists(file_path):
                os.makedirs(file_path)
            html_file_path = os.path.join(file_path, name)
        else:
            html_file_path = name
        page_source = self.get_page_source()
        last_page = self.get_current_url()
        meta_charset = '<meta charset="utf-8">'
        rendered_source = ""
        if "://" in last_page:
            base_href_html = log_helper.get_base_href_html(last_page)
            if ' charset="' not in page_source:
                rendered_source = "%s\n%s\n%s" % (
                    base_href_html, meta_charset, page_source
                )
            else:
                rendered_source = "%s\n%s" % (base_href_html, page_source)
        else:
            rendered_source = page_source
        html_file = open(html_file_path, mode="w+", encoding="utf-8")
        html_file.write(rendered_source)
        html_file.close()

    def save_as_html(self, name, folder=None):
        """Same as self.save_page_source()"""
        self.save_page_source(name, folder=folder)

    def save_screenshot(self, name, folder=None, selector=None):
        filename = name
        if folder:
            filename = os.path.join(folder, name)
        if not selector:
            self.loop.run_until_complete(
                self.page.save_screenshot(filename)
            )
        else:
            self.select(selector).save_screenshot(filename)

    def print_to_pdf(self, name, folder=None):
        filename = name
        if folder:
            filename = os.path.join(folder, name)
        self.loop.run_until_complete(self.page.print_to_pdf(filename))

    def save_as_pdf(self, *args, **kwargs):
        self.print_to_pdf(*args, **kwargs)

    def save_as_pdf_to_logs(self, name=None):
        """Saves the page as a PDF to the "latest_logs/" folder.
        Naming is automatic:
            If NO NAME provided: "_1_PDF.pdf", "_2_PDF.pdf", etc.
            If NAME IS provided, then: "_1_name.pdf", "_2_name.pdf", etc."""
        script_logpath = os.path.join(self.log_path, self.__get_script_id())
        self.__create_log_path_as_needed(script_logpath)
        if name:
            name = str(name)
        self.__saved_pdf_count += 1
        if not name or len(name) == 0:
            name = "_%s_PDF.pdf" % self.__saved_pdf_count
        else:
            pre_name = "_%s_" % self.__saved_pdf_count
            if len(name) >= 4 and name[-4:].lower() == ".pdf":
                name = name[:-4]
                if len(name) == 0:
                    name = "PDF"
            name = "%s%s.pdf" % (pre_name, name)
        sb_config._has_logs = True
        return self.print_to_pdf(name, folder=script_logpath)

    def save_screenshot_to_logs(self, name=None, selector=None):
        """Saves a screenshot of the current page to the "latest_logs/" folder.
        Naming is automatic:
            If NO NAME provided: "_1_screenshot.png", "_2_screenshot.png", etc.
            If NAME IS provided, it becomes: "_1_name.png", "_2_name.png", etc.
        The screenshot will include the entire page unless a selector is given.
        If a provided selector is not found, then takes a full-page screenshot.
        The screenshot will be in PNG format."""
        script_logpath = os.path.join(self.log_path, self.__get_script_id())
        self.__create_log_path_as_needed(script_logpath)
        if name:
            name = str(name)
        self.__screenshot_count += 1
        if not name or len(name) == 0:
            name = "_%s_screenshot.png" % self.__screenshot_count
        else:
            pre_name = "_%s_" % self.__screenshot_count
            if len(name) >= 4 and name[-4:].lower() == ".png":
                name = name[:-4]
                if len(name) == 0:
                    name = "screenshot"
            name = "%s%s.png" % (pre_name, name)
        if selector:
            if self.is_element_present(selector):
                return self.save_screenshot(
                    name, folder=script_logpath, selector=selector
                )
        sb_config._has_logs = True
        return self.save_screenshot(name, folder=script_logpath)

    def save_page_source_to_logs(self, name=None):
        """Saves the page HTML to the "latest_logs/" folder.
        Naming is automatic:
            If NO NAME provided: "_1_source.html", "_2_source.html", etc.
            If NAME IS provided, then: "_1_name.html", "_2_name.html", etc."""
        script_logpath = os.path.join(self.log_path, self.__get_script_id())
        self.__create_log_path_as_needed(script_logpath)
        if name:
            name = str(name)
        self.__page_source_count += 1
        if not name or len(name) == 0:
            name = "_%s_source.html" % self.__page_source_count
        else:
            pre_name = "_%s_" % self.__page_source_count
            if len(name) >= 4 and name[-4:].lower() == ".html":
                name = name[:-4]
                if len(name) == 0:
                    name = "source"
            name = "%s%s.html" % (pre_name, name)
        sb_config._has_logs = True
        return self.save_page_source(name, folder=script_logpath)

    def save_as_html_to_logs(self, name=None):
        """Same as save_page_source_to_logs()."""
        self.save_page_source_to_logs(name=name)

    def save_data_to_logs(self, data, file_name=None):
        """Saves data to the "latest_logs/" data folder of the current script.
        If no file_name, file_name becomes: "data_1.txt", "data_2.txt", etc.
        Useful variables for getting the "latest_logs/" or script data folders:
            self.log_path OR self.log_abspath  (For the top-level folder)
            self.data_path OR self.data_abspath  (Individual script folders)
        If a file_name is given with no extension, adds ".txt" to the end."""
        script_logpath = os.path.join(self.log_path, self.__get_script_id())
        self.__create_log_path_as_needed(script_logpath)
        if file_name:
            file_name = str(file_name)
        if not file_name or len(file_name) == 0:
            self.__logs_data_count += 1
            file_name = "data_%s.txt" % self.__logs_data_count
        elif "." not in file_name:
            file_name = "%s.txt" % file_name
        self.__last_data_file = file_name
        sb_config._has_logs = True
        destination_folder = script_logpath
        page_utils._save_data_as(data, destination_folder, file_name)

    def append_data_to_logs(self, data, file_name=None):
        """Saves data to the "latest_logs/" folder of the current script.
        If no file_name, file_name becomes the last data file used in
            save_data_to_logs() or append_data_to_logs().
        If neither method was called before, creates "data_1.txt"."""
        script_logpath = os.path.join(self.log_path, self.__get_script_id())
        self.__create_log_path_as_needed(script_logpath)
        if file_name:
            file_name = str(file_name)
        if (not file_name or len(file_name) == 0) and self.__last_data_file:
            file_name = self.__last_data_file
        elif not file_name or len(file_name) == 0:
            if self.__logs_data_count == 0:
                self.__logs_data_count += 1
            file_name = "data_%s.txt" % self.__logs_data_count
        elif "." not in file_name:
            file_name = "%s.txt" % file_name
        self.__last_data_file = file_name
        sb_config._has_logs = True
        destination_folder = script_logpath
        page_utils._append_data_to_file(data, destination_folder, file_name)

    def __get_script_id(self):
        if hasattr(sb_config, "_cdp_saved_id") and sb_config._cdp_saved_id:
            return sb_config._cdp_saved_id
        else:
            stack_base = traceback.format_stack()[0].split(", in ")[0]
            test_base = stack_base.split(os.sep)[-1]
            return test_base.split('"')[0]

    def __create_log_path_as_needed(self, script_logpath):
        if not os.path.exists(script_logpath):
            try:
                os.makedirs(script_logpath)
            except Exception:
                pass


class Chrome(CDPMethods):
    def __init__(self, url=None, **kwargs):
        stack_base = traceback.format_stack()[0].split(", in ")[0]
        test_base = stack_base.split(os.sep)[-1]
        filename = test_base.split('"')[0]
        linename = ".line_" + test_base.split(", line ")[-1]
        context_id = filename.split(".")[0] + linename
        sb_config._cdp_saved_id = context_id
        if not url:
            url = "about:blank"
        loop = asyncio.new_event_loop()
        kwargs["loop"] = loop
        driver = cdp_util.start_sync(**kwargs)
        page = loop.run_until_complete(driver.get(url))
        self.headless = driver.config.headless
        self.headed = not self.headless
        wait_timeout = 45.0
        if hasattr(sb_config, "_cdp_proxy") and sb_config._cdp_proxy:
            wait_timeout = 65.0
        try:
            loop.run_until_complete(
                asyncio.wait_for(page.wait(), timeout=wait_timeout)
            )
        except asyncio.TimeoutError:
            pass
        except Exception:
            pass
        with suppress(Exception):
            # This section calls solve_captcha() automatically as needed
            page_title = loop.run_until_complete(page.get_title())
            if "..." in page_title or "…" in page_title:
                time.sleep(0.65)  # See if resolved automatically
                if shared_utils.is_linux():
                    time.sleep(0.222)  # Add wait time on Linux
                loop.run_until_complete(page.wait(0.15))
                page_title = loop.run_until_complete(page.get_title())
                if "..." in page_title or "…" in page_title:
                    loop.run_until_complete(page.wait(0.1))
                    if shared_utils.is_linux():
                        time.sleep(0.122)  # Add wait time on Linux
                    loop.run_until_complete(page.solve_captcha())
                    time.sleep(0.1)
                    loop.run_until_complete(page.wait(0.1))
        super().__init__(loop, page, driver)
