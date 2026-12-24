"""CDP-Driver is based on NoDriver"""
from __future__ import annotations
import asyncio
import atexit
import fasteners
import http.cookiejar
import json
import logging
import os
import pathlib
import pickle
import psutil
import re
import shutil
import sys
import time
import urllib.parse
import urllib.request
import warnings
from collections import defaultdict
from contextlib import suppress
from seleniumbase import config as sb_config
from seleniumbase.config import settings
from seleniumbase.fixtures import constants
from seleniumbase.fixtures import shared_utils
import mycdp as cdp
from . import cdp_util as util
from . import tab
from ._contradict import ContraDict
from .config import PathLike, Config, is_posix
from .connection import Connection

logger = logging.getLogger(__name__)


def get_registered_instances():
    return __registered__instances__


def deconstruct_browser():
    for _ in __registered__instances__:
        if not _.stopped:
            _.stop(deconstruct=True)
        max_attempts = 5
        for attempt in range(max_attempts):
            try:
                if _.config and not _.config.uses_custom_data_dir:
                    if os.path.exists(_.config.user_data_dir):
                        shutil.rmtree(
                            _.config.user_data_dir, ignore_errors=False
                        )
                    if not os.path.exists(_.config.user_data_dir):
                        logger.debug(
                            "Temp profile %s was removed."
                            % _.config.user_data_dir
                        )
                        break
                    else:
                        time.sleep(0.12)
            except FileNotFoundError:
                logger.debug(
                    "Temp profile %s was removed." % _.config.user_data_dir
                )
                break
            except (PermissionError, OSError) as e:
                if attempt == max_attempts - 1:
                    logger.debug(
                        "Problem removing data dir %s.\n"
                        "Consider checking whether it's there "
                        "and remove it by hand.\nError: %s"
                        % (_.config.user_data_dir, e)
                    )
                    break
                time.sleep(0.12)
                continue


class Browser:
    """
    The Browser object is the "root" of the hierarchy
    and contains a reference to the browser parent process.
    There should usually be only 1 instance of this.
    All opened tabs, extra browser screens,
    and resources will not cause a new Browser process,
    but rather create additional :class:`Tab` objects.
    So, besides starting your instance and first/additional tabs,
    you don't actively use it a lot under normal conditions.
    Tab objects will represent and control:
     - tabs (as you know them)
     - browser windows (new window)
     - iframe
     - background processes
    Note:
    The Browser object is not instantiated by __init__
    but using the asynchronous :meth:`Browser.create` method.
    Note:
    In Chromium based browsers, there is a parent process which keeps
    running all the time, even if there are no visible browser windows.
    Sometimes it's stubborn to close it, so make sure that after using
    this library, the browser is correctly and fully closed/exited/killed.
    """
    _process: asyncio.subprocess.Process
    _process_pid: int
    _http: HTTPApi = None
    _cookies: CookieJar = None
    config: Config
    connection: Connection

    @classmethod
    async def create(
        cls,
        config: Config = None,
        *,
        user_data_dir: PathLike = None,
        headless: bool = False,
        incognito: bool = False,
        guest: bool = False,
        browser_executable_path: PathLike = None,
        browser_args: list[str] = None,
        sandbox: bool = True,
        host: str = None,
        port: int = None,
        **kwargs,
    ) -> Browser:
        """Entry point for creating an instance."""
        if not config:
            config = Config(
                user_data_dir=user_data_dir,
                headless=headless,
                incognito=incognito,
                guest=guest,
                browser_executable_path=browser_executable_path,
                browser_args=browser_args or [],
                sandbox=sandbox,
                host=host,
                port=port,
                **kwargs,
            )
        try:
            instance = cls(config)
            await instance.start()
        except Exception:
            time.sleep(0.15)
            instance = cls(config)
            await instance.start()
        return instance

    def __init__(self, config: Config, **kwargs):
        """
        Constructor. To create a instance, use :py:meth:`Browser.create(...)`
        :param config:
        """
        self._main_loop = None
        try:
            self._main_loop = asyncio.get_running_loop()
        except RuntimeError:
            raise RuntimeError(
                "{0} objects of this class are created "
                "using await {0}.create()".format(
                    self.__class__.__name__
                )
            )
        self.config = config
        self.targets: list = []
        self.info = None
        self._target = None
        self._process = None
        self._process_pid = None
        self._keep_user_data_dir = None
        self._is_updating = asyncio.Event()
        self.connection: Connection = None
        logger.debug("Session object initialized: %s" % vars(self))

    @property
    def websocket_url(self):
        return self.info.webSocketDebuggerUrl

    @property
    def main_tab(self) -> tab.Tab:
        """Returns the target which was launched with the browser."""
        return sorted(
            self.targets, key=lambda x: x.type_ == "page", reverse=True
        )[0]

    @property
    def tabs(self) -> list[tab.Tab]:
        """Returns the current targets which are of type "page"."""
        tabs = filter(lambda item: item.type_ == "page", self.targets)
        return list(tabs)

    @property
    def cookies(self) -> CookieJar:
        if not self._cookies:
            self._cookies = CookieJar(self)
        return self._cookies

    @property
    def stopped(self):
        if self._process and self._process.returncode is None:
            return False
        return True

    async def wait(self, time: float | int = 1) -> Browser:
        """Wait for <time> seconds. Important to use,
        especially in between page navigation.
        :param time:
        """
        return await asyncio.sleep(time, result=self)

    sleep = wait
    """Alias for wait"""
    async def _handle_target_update(
        self,
        event: (
            cdp.target.TargetInfoChanged
            | cdp.target.TargetDestroyed
            | cdp.target.TargetCreated
            | cdp.target.TargetCrashed
        ),
    ):
        """This is an internal handler which updates the targets
        when Chrome emits the corresponding event."""
        if isinstance(event, cdp.target.TargetInfoChanged):
            target_info = event.target_info
            current_tab = next(
                filter(
                    lambda item: item.target_id == target_info.target_id,
                    self.targets,
                )
            )
            current_target = current_tab.target
            if logger.getEffectiveLevel() <= 10:
                changes = util.compare_target_info(
                    current_target, target_info
                )
                changes_string = ""
                for change in changes:
                    key, old, new = change
                    changes_string += f"\n{key}: {old} => {new}\n"
                logger.debug(
                    "Target #%d has changed: %s"
                    % (self.targets.index(current_tab), changes_string)
                )
                current_tab.target = target_info
        elif isinstance(event, cdp.target.TargetCreated):
            target_info: cdp.target.TargetInfo = event.target_info
            websocket_url = (
                f"ws://{self.config.host}:{self.config.port}"
                f"/devtools/{target_info.type_ or 'page'}"
                f"/{target_info.target_id}"
            )
            async with tab.Tab(
                websocket_url=websocket_url,
                target=target_info,
                browser=self
            ) as new_target:
                self.targets.append(new_target)
                logger.debug(
                    "Target #%d created => %s"
                    % (len(self.targets), new_target)
                )
        elif isinstance(event, cdp.target.TargetDestroyed):
            current_tab = next(
                filter(
                    lambda item: item.target_id == event.target_id,
                    self.targets,
                )
            )
            logger.debug(
                "Target removed. id # %d => %s"
                % (self.targets.index(current_tab), current_tab)
            )
            self.targets.remove(current_tab)

    def is_running(self):
        """Check if the browser is still running."""
        if not getattr(self, "_process_pid", None):
            return False
        # Not good enough: return psutil.pid_exists(self._process_pid)
        try:
            process = psutil.Process(self._process_pid)
            # Check for PID recycling: Is this actually our process?
            if hasattr(self, "_process_create_time"):
                if process.create_time() != self._process_create_time:
                    return False  # The PID was reused by a different process!
            # If the process is a zombie, assume the browser isn't running
            return process.status() != psutil.STATUS_ZOMBIE
        except psutil.NoSuchProcess:
            return False
        except Exception:
            return None

    def get_rd_host(self):
        return self.config.host

    def get_rd_port(self):
        return self.config.port

    def get_rd_url(self):
        """Returns the remote-debugging URL, which is used for
        allowing the Playwright integration to launch stealthy.
        Also fixes a NodeJS compatibility issue on old versions
        of macOS when using Playwright versions 1.65.0 or newer.
        Also sets an environment variable to hide this warning:
        Deprecation: "url.parse() behavior is not standardized".
        (github.com/microsoft/playwright-python/issues/3016)"""
        os.environ["NODE_NO_WARNINGS"] = "1"
        shared_utils.fix_playwright_node_compatibility()
        host = self.config.host
        port = self.config.port
        return f"http://{host}:{port}"

    def get_endpoint_url(self):
        return self.get_rd_url()

    def get_port(self):
        return self.get_rd_port()

    async def set_auth(self, username, password, tab):
        async def auth_challenge_handler(event: cdp.fetch.AuthRequired):
            await tab.send(
                cdp.fetch.continue_with_auth(
                    request_id=event.request_id,
                    auth_challenge_response=cdp.fetch.AuthChallengeResponse(
                        response="ProvideCredentials",
                        username=username,
                        password=password,
                    ),
                )
            )

        async def req_paused(event: cdp.fetch.RequestPaused):
            await tab.send(
                cdp.fetch.continue_request(request_id=event.request_id)
            )

        tab.add_handler(
            cdp.fetch.RequestPaused,
            lambda event: asyncio.create_task(req_paused(event)),
        )

        tab.add_handler(
            cdp.fetch.AuthRequired,
            lambda event: asyncio.create_task(auth_challenge_handler(event)),
        )

        await tab.send(cdp.fetch.enable(handle_auth_requests=True))

    async def get(
        self,
        url="about:blank",
        new_tab: bool = False,
        new_window: bool = False,
        **kwargs,
    ) -> tab.Tab:
        """Top level get. Utilizes the first tab to retrieve given url.
        Convenience function known from selenium.
        This function detects when DOM events have fired during navigation.
        :param url: The URL to navigate to
        :param new_tab: Open new tab
        :param new_window: Open new window
        :return: Page
        """
        await asyncio.sleep(0.005)
        if url and ":" not in url:
            url = "https://" + url
        if new_tab or new_window:
            # Create new target using the browser session.
            target_id = await self.connection.send(
                cdp.target.create_target(
                    url, new_window=new_window, enable_begin_frame_control=True
                )
            )
            connection: tab.Tab = next(
                filter(
                    lambda item: (
                        item.type_ == "page" and item.target_id == target_id
                    ),
                    self.targets,
                )
            )
            connection.browser = self
        else:
            try:
                # Most recently opened tab
                connection = self.targets[-1]
                await connection.sleep(0.005)
            except Exception:
                # First tab from browser.tabs
                connection: tab.Tab = next(
                    filter(lambda item: item.type_ == "page", self.targets)
                )
                await connection.sleep(0.005)
        _cdp_downloads_path = None
        _cdp_timezone = None
        _cdp_user_agent = ""
        _cdp_locale = None
        _cdp_platform = None
        _cdp_disable_csp = None
        _cdp_geolocation = None
        _cdp_mobile_mode = None
        _cdp_recorder = None
        _cdp_ad_block = None
        if getattr(sb_config, "_cdp_downloads_path", None):
            _cdp_downloads_path = sb_config._cdp_downloads_path
        if getattr(sb_config, "_cdp_timezone", None):
            _cdp_timezone = sb_config._cdp_timezone
        if getattr(sb_config, "_cdp_user_agent", None):
            _cdp_user_agent = sb_config._cdp_user_agent
        if getattr(sb_config, "_cdp_locale", None):
            _cdp_locale = sb_config._cdp_locale
        if getattr(sb_config, "_cdp_platform", None):
            _cdp_platform = sb_config._cdp_platform
        if getattr(sb_config, "_cdp_geolocation", None):
            _cdp_geolocation = sb_config._cdp_geolocation
        if getattr(sb_config, "_cdp_mobile_mode", None):
            _cdp_mobile_mode = sb_config._cdp_mobile_mode
        if getattr(sb_config, "ad_block_on", None):
            _cdp_ad_block = sb_config.ad_block_on
        if getattr(sb_config, "disable_csp", None):
            _cdp_disable_csp = sb_config.disable_csp
        if "downloads_path" in kwargs:
            _cdp_downloads_path = kwargs["downloads_path"]
        if "timezone" in kwargs:
            _cdp_timezone = kwargs["timezone"]
        elif "tzone" in kwargs:
            _cdp_timezone = kwargs["tzone"]
        if "user_agent" in kwargs:
            _cdp_user_agent = kwargs["user_agent"]
        elif "agent" in kwargs:
            _cdp_user_agent = kwargs["agent"]
        if "locale" in kwargs:
            _cdp_locale = kwargs["locale"]
        elif "lang" in kwargs:
            _cdp_locale = kwargs["lang"]
        elif "locale_code" in kwargs:
            _cdp_locale = kwargs["locale_code"]
        if "platform" in kwargs:
            _cdp_platform = kwargs["platform"]
        elif "plat" in kwargs:
            _cdp_platform = kwargs["plat"]
        if "disable_csp" in kwargs:
            _cdp_disable_csp = kwargs["disable_csp"]
        if "geolocation" in kwargs:
            _cdp_geolocation = kwargs["geolocation"]
        elif "geoloc" in kwargs:
            _cdp_geolocation = kwargs["geoloc"]
        if "ad_block" in kwargs:
            _cdp_ad_block = kwargs["ad_block"]
        if "mobile" in kwargs:
            _cdp_mobile_mode = kwargs["mobile"]
        if "recorder" in kwargs:
            _cdp_recorder = kwargs["recorder"]
        headless = self.config.headless
        await connection.sleep(0.01)
        await connection.send(cdp.network.enable())
        await connection.sleep(0.01)
        await connection.set_downloads_folder(_cdp_downloads_path)
        if _cdp_timezone:
            await connection.set_timezone(_cdp_timezone)
        _accept_language = None
        if _cdp_locale:
            _accept_language, _ = shared_utils.normalize_locale(_cdp_locale)
            await connection.set_locale(_cdp_locale)
        if _cdp_user_agent or _accept_language or _cdp_platform or headless:
            if (
                (headless and not _cdp_user_agent)
                or (_cdp_user_agent and "Headless" in _cdp_user_agent)
            ):
                agent = await self.main_tab.evaluate("navigator.userAgent")
                if agent and "Headless" in agent:
                    _cdp_user_agent = agent.replace("Headless", "")
                else:
                    _cdp_user_agent = agent
            await connection.set_user_agent(
                user_agent=_cdp_user_agent,
                accept_language=_accept_language,
                platform=_cdp_platform,
            )
        if _cdp_ad_block:
            await connection.send(cdp.network.set_blocked_urls(
                urls=[
                    "*.cloudflareinsights.com*",
                    "*.googlesyndication.com*",
                    "*.googletagmanager.com*",
                    "*.google-analytics.com*",
                    "*.amazon-adsystem.com*",
                    "*.adsafeprotected.com*",
                    "*.m.media-amazon.com*",
                    "*.ads.linkedin.com*",
                    "*.casalemedia.com*",
                    "*.doubleclick.net*",
                    "*.admanmedia.com*",
                    "*.quantserve.com*",
                    "*.ads.simpli.fi*",
                    "*.fastclick.net*",
                    "*.snigelweb.com*",
                    "*.bidswitch.net*",
                    "*.360yield.com*",
                    "*.adthrive.com*",
                    "*.pubmatic.com*",
                    "*.id5-sync.com*",
                    "*.moatads.com*",
                    "*.viously.com*",
                    "*.dotomi.com*",
                    "*.adsrvr.org*",
                    "*.atmtd.com*",
                    "*.liadm.com*",
                    "*.loopme.me*",
                    "*.flashb.id*",
                    "*.adnxs.com*",
                    "*.openx.net*",
                    "*.tapad.com*",
                    "*.3lift.com*",
                    "*.turn.com*",
                    "*.2mdn.net*",
                    "*.cpx.to*",
                    "*.ad.gt*",
                ]
            ))
            time.sleep(0.02)
            await self.wait(0.02)
            await connection.sleep(0.03)
        if _cdp_geolocation:
            await connection.set_geolocation(_cdp_geolocation)
        if _cdp_disable_csp:
            await connection.send(cdp.page.set_bypass_csp(enabled=True))
        if _cdp_mobile_mode:
            await connection.send(
                cdp.emulation.set_device_metrics_override(
                    width=412, height=732, device_scale_factor=3, mobile=True
                )
            )
        elif headless:
            try:
                # Configure the virtual screen.
                # cdp.emulation.get_screen_infos() and update_screen()
                # are supported on Chrome 142 and newer.
                # If run on older Chrome versions, the try/except handles it.
                screen_infos = await connection.send(
                    cdp.emulation.get_screen_infos()
                )
                if not screen_infos:
                    raise Exception("No virtual screens available!")
                screen = screen_infos[0]
                await connection.send(
                    cdp.emulation.update_screen(
                        screen_id=screen.id_,
                        width=1920,
                        height=1080,
                        work_area_insets=cdp.emulation.WorkAreaInsets(
                            bottom=16,
                        ),
                    )
                )
            except Exception:
                # Fallback for older Chrome versions. (Less than 142)
                # Configure the browser viewport.
                with suppress(Exception):
                    await connection.send(
                        cdp.emulation.set_device_metrics_override(
                            width=settings.HEADLESS_START_WIDTH,
                            height=settings.HEADLESS_START_HEIGHT,
                            device_scale_factor=1,
                            mobile=False,
                        )
                    )
            with suppress(Exception):
                # Update headless notification permissions for stealth
                perm = cdp.browser.PermissionDescriptor(name="notifications")
                await connection.send(
                    cdp.browser.set_permission(
                        permission=perm,
                        setting=cdp.browser.PermissionSetting.PROMPT,
                    )
                )
        # (The code below is for the Chrome 142 extension fix)
        if (
            getattr(sb_config, "_cdp_proxy", None)
            and "@" in sb_config._cdp_proxy
            and "auth" not in kwargs
        ):
            username_and_password = sb_config._cdp_proxy.split("@")[0]
            proxy_user = username_and_password.split(":")[0]
            proxy_pass = username_and_password.split(":")[1]
            if (
                hasattr(self.main_tab, "_last_auth")
                and self.main_tab._last_auth == username_and_password
            ):
                pass  # Auth was already set
            else:
                self.main_tab._last_auth = username_and_password
                await self.set_auth(proxy_user, proxy_pass, self.tabs[0])
                time.sleep(0.25)
        if "auth" in kwargs and kwargs["auth"] and ":" in kwargs["auth"]:
            username_and_password = kwargs["auth"]
            proxy_user = username_and_password.split(":")[0]
            proxy_pass = username_and_password.split(":")[1]
            if (
                hasattr(self.main_tab, "_last_auth")
                and self.main_tab._last_auth == username_and_password
            ):
                pass  # Auth was already set
            else:
                self.main_tab._last_auth = username_and_password
                await self.set_auth(proxy_user, proxy_pass, self.tabs[0])
                time.sleep(0.25)
        await connection.sleep(0.15)
        try:
            frame_id, loader_id, *_ = await connection.send(
                cdp.page.navigate(url)
            )
        except Exception:
            await connection.sleep(0.05)
            await self.wait(0.05)
            frame_id, loader_id, *_ = await connection.send(
                cdp.page.navigate(url)
            )
        major_browser_version = None
        try:
            major_browser_version = (
                int(self.info["Browser"].split("/")[-1].split(".")[0])
            )
        except Exception:
            pass
        if (
            not hasattr(sb_config, "binary_location")
            or not sb_config.binary_location
        ):
            sb_config.binary_location = "_chrome_"
        if (
            _cdp_recorder
            and (
                not hasattr(sb_config, "browser")
                or (
                    sb_config.browser == "chrome"
                    and (
                        not major_browser_version
                        or major_browser_version >= 142
                    )
                    and not any(
                        name in sb_config.binary_location
                        for name in (
                            "chromium", "cft", "brave", "opera", "comet",
                        )
                    )
                )
            )
        ):
            # (The code below is for the Chrome 142 extension fix)
            from seleniumbase.js_code.recorder_js import recorder_js

            cdp_page_asteond = cdp.page.add_script_to_evaluate_on_new_document
            await connection.send(cdp.page.enable())
            await connection.send(
                cdp.page.add_script_to_evaluate_on_new_document(
                    source=recorder_js, run_immediately=False
                )
            )
            if not getattr(self, "_recorder_new_tab_hooked", False):
                self._recorder_new_tab_hooked = True
                browser_ref = self
                rec_js = recorder_js
                configured_targets: set[str] = set()

                async def _apply_recorder_to_target(
                    target_id: str, evaluate_now: bool = True
                ):
                    target_tab = None
                    for _ in range(25):
                        target_tab = next(
                            (
                                item
                                for item in browser_ref.targets
                                if item.target_id == target_id
                            ),
                            None,
                        )
                        if target_tab is not None:
                            break
                        await asyncio.sleep(0.02)
                    if target_tab is None:
                        return
                    with suppress(Exception):
                        if target_id not in configured_targets:
                            configured_targets.add(target_id)
                            await target_tab.send(cdp.page.enable())
                            await target_tab.send(
                                cdp_page_asteond(
                                    source=rec_js, run_immediately=True,
                                )
                            )
                        if evaluate_now:
                            await asyncio.sleep(0.1)
                            await target_tab.evaluate(rec_js)

                async def _on_target_created(
                    event: cdp.target.TargetCreated,
                ):
                    target_info = event.target_info
                    if (target_info.type_ or "page") == "page":
                        await _apply_recorder_to_target(
                            target_info.target_id, evaluate_now=True
                        )

                async def _on_target_changed(
                    event: cdp.target.TargetInfoChanged,
                ):
                    target_info = event.target_info
                    if (target_info.type_ or "page") == "page":
                        await _apply_recorder_to_target(
                            target_info.target_id, evaluate_now=True
                        )

                self.connection.add_handler(
                    cdp.target.TargetCreated,
                    lambda event: asyncio.create_task(
                        _on_target_created(event)
                    ),
                )
                self.connection.add_handler(
                    cdp.target.TargetInfoChanged,
                    lambda event: asyncio.create_task(
                        _on_target_changed(event)
                    ),
                )
            await connection.sleep(0.05)
            await self.wait(0.05)
            await connection.send(cdp.runtime.evaluate(recorder_js))
        # Update the frame_id on the tab
        connection.frame_id = frame_id
        connection.browser = self
        # Give settings time to take effect
        await connection.sleep(0.25)
        await self.wait(0.05)
        with suppress(Exception):
            # This section calls solve_captcha() automatically as needed
            conn = connection
            page_title = await conn.get_title()
            if "..." in page_title or "…" in page_title:
                with suppress(Exception):
                    await asyncio.wait_for(conn.wait(), timeout=1)
                await asyncio.sleep(0.65)  # See if resolved automatically
                if await asyncio.to_thread(shared_utils.is_linux):
                    await asyncio.sleep(0.222)  # Add wait time on Linux
                await conn.wait(0.15)
                with suppress(Exception):
                    await asyncio.wait_for(conn.wait(0.1), timeout=0.5)
                page_title = await conn.get_title()
                if "..." in page_title or "…" in page_title:
                    await conn.wait(0.1)
                    if shared_utils.is_linux():
                        await asyncio.sleep(0.122)  # Add wait time on Linux
                    await conn.solve_captcha()
                    await asyncio.sleep(0.055)
                    await conn.wait(0.055)
                    with suppress(Exception):
                        await asyncio.wait_for(conn.wait(0.055), timeout=0.5)
        return connection

    async def start(self=None) -> Browser:
        """Launches the actual browser."""
        if not self:
            warnings.warn(
                "Use ``await Browser.create()`` to create a new instance!"
            )
            return
        if self._process or self._process_pid:
            if self._process.returncode is not None:
                return await self.create(config=self.config)
            warnings.warn(
                "Ignored! This call has no effect when already running!"
            )
            return
        # self.config.update(kwargs)
        connect_existing = False
        if self.config.host is not None and self.config.port is not None:
            connect_existing = True
        else:
            self.config.host = "127.0.0.1"
            self.config.port = util.free_port()
        if not connect_existing:
            logger.debug(
                "BROWSER EXECUTABLE PATH: %s"
                % self.config.browser_executable_path,
            )
            if not pathlib.Path(self.config.browser_executable_path).exists():
                raise FileNotFoundError(
                    (
                        """
                    ---------------------------------------
                    Could not determine browser executable.
                    ---------------------------------------
                    Browser must be installed in the default location / path!
                    If you are sure about the browser executable,
                    set it using `browser_executable_path='{}` parameter."""
                    ).format(
                        "/path/to/your/browser/executable"
                        if is_posix
                        else "c:/path/to/your/browser.exe"
                    )
                )
        if getattr(self.config, "_extensions", None):
            self.config.add_argument(
                "--load-extension=%s"
                % ",".join(str(_) for _ in self.config._extensions)
            )
        exe = self.config.browser_executable_path
        params = self.config()
        logger.debug(
            "Starting\n\texecutable :%s\n\narguments:\n%s",
            exe,
            "\n\t".join(params),
        )
        if not connect_existing:
            self._process: asyncio.subprocess.Process = (
                await asyncio.create_subprocess_exec(
                    exe,
                    *params,
                    stdin=asyncio.subprocess.DEVNULL,
                    stdout=asyncio.subprocess.DEVNULL,
                    stderr=asyncio.subprocess.DEVNULL,
                    close_fds=is_posix,
                )
            )
            await asyncio.sleep(0.05)
            self._process_pid = self._process.pid
            try:
                self._process_create_time = (
                    psutil.Process(self._process_pid).create_time()
                )
            except Exception:
                self._process_create_time = None
        await asyncio.sleep(0.05)
        self._http = HTTPApi((self.config.host, self.config.port))
        await asyncio.sleep(0.05)
        get_registered_instances().add(self)
        await asyncio.sleep(0.15)
        max_attempts = 20
        for attempt in range(max_attempts):
            try:
                self.info = ContraDict(
                    await self._http.get("version"), silent=True
                )
            except (Exception,):
                if attempt == max_attempts - 1:
                    logger.debug("Could not start", exc_info=True)
                else:
                    await self.sleep(0.2)
            else:
                break
        if not self.info:
            chromium = "Chromium"
            if getattr(sb_config, "_cdp_browser", None):
                chromium = sb_config._cdp_browser
                chromium = chromium[0].upper() + chromium[1:]
            message = "Failed to connect to the browser"
            if not exe or not os.path.exists(exe):
                message = (
                    "%s executable not found. Is it installed?" % chromium
                )
            dash_len = len(message)
            dashes = "-" * dash_len
            raise Exception(
                """
                %s
                %s
                %s
                """ % (dashes, message, dashes)
            )
        await asyncio.sleep(0.03)
        self.connection = Connection(
            self.info.webSocketDebuggerUrl, browser=self
        )
        await asyncio.sleep(0.03)
        if self.config.autodiscover_targets:
            logger.debug("Enabling autodiscover targets")
            self.connection.handlers[cdp.target.TargetInfoChanged] = [
                self._handle_target_update
            ]
            self.connection.handlers[cdp.target.TargetCreated] = [
                self._handle_target_update
            ]
            self.connection.handlers[cdp.target.TargetDestroyed] = [
                self._handle_target_update
            ]
            self.connection.handlers[cdp.target.TargetCrashed] = [
                self._handle_target_update
            ]
            await self.connection.send(
                cdp.target.set_discover_targets(discover=True)
            )
        await self
        # self.connection.handlers[cdp.inspector.Detached] = [self.stop]
        # return self

    async def grant_permissions(
        self,
        permissions: list[str] | str,
        origin: str | None = None,
    ):
        """Grant specific permissions to the current window.
        Applies to all origins if no origin is specified."""
        if isinstance(permissions, str):
            permissions = [permissions]
        await self.connection.send(
            cdp.browser.grant_permissions(permissions, origin)
        )

    async def grant_all_permissions(self):
        """
        Grant permissions for:
            audioCapture
            backgroundSync
            backgroundFetch
            clipboardReadWrite
            clipboardSanitizedWrite
            displayCapture
            durableStorage
            geolocation
            idleDetection
            localFonts
            midi
            midiSysex
            nfc
            notifications
            paymentHandler
            periodicBackgroundSync
            sensors
            storageAccess
            topLevelStorageAccess
            videoCapture
            wakeLockScreen
            wakeLockSystem
            windowManagement
        """
        permissions = [
            "audioCapture",
            "backgroundSync",
            "backgroundFetch",
            "clipboardReadWrite",
            "clipboardSanitizedWrite",
            "displayCapture",
            "durableStorage",
            "geolocation",
            "idleDetection",
            "localFonts",
            "midi",
            "midiSysex",
            "nfc",
            "notifications",
            "paymentHandler",
            "periodicBackgroundSync",
            "sensors",
            "storageAccess",
            "topLevelStorageAccess",
            "videoCapture",
            "wakeLockScreen",
            "wakeLockSystem",
            "windowManagement",
        ]
        await self.connection.send(cdp.browser.grant_permissions(permissions))

    async def reset_permissions(self):
        """Reset permissions for all origins on the current window."""
        await self.connection.send(cdp.browser.reset_permissions())

    async def tile_windows(self, windows=None, max_columns: int = 0):
        import math
        try:
            import mss
        except Exception:
            pip_find_lock = fasteners.InterProcessLock(
                constants.PipInstall.FINDLOCK
            )
            with pip_find_lock:  # Prevent issues with multiple processes
                shared_utils.pip_install("mss")
            import mss
        m = mss.mss()
        screen, screen_width, screen_height = 3 * (None,)
        if m.monitors and len(m.monitors) >= 1:
            screen = m.monitors[0]
            screen_width = screen["width"]
            screen_height = screen["height"]
        if not screen or not screen_width or not screen_height:
            warnings.warn("No monitors detected!")
            return
        await self
        distinct_windows = defaultdict(list)
        if windows:
            tabs = windows
        else:
            tabs = self.tabs
        for _tab in tabs:
            window_id, bounds = await _tab.get_window()
            distinct_windows[window_id].append(_tab)
        num_windows = len(distinct_windows)
        req_cols = max_columns or int(num_windows * (19 / 6))
        req_rows = int(num_windows / req_cols)
        while req_cols * req_rows < num_windows:
            req_rows += 1
        box_w = math.floor((screen_width / req_cols) - 1)
        box_h = math.floor(screen_height / req_rows)
        distinct_windows_iter = iter(distinct_windows.values())
        grid = []
        for x in range(req_cols):
            for y in range(req_rows):
                try:
                    tabs = next(distinct_windows_iter)
                except StopIteration:
                    continue
                if not tabs:
                    continue
                tab = tabs[0]
                try:
                    pos = [x * box_w, y * box_h, box_w, box_h]
                    grid.append(pos)
                    await tab.set_window_size(*pos)
                except Exception:
                    logger.info(
                        "Could not set window size. Exception => ",
                        exc_info=True,
                    )
                    continue
        return grid

    async def _get_targets(self) -> list[cdp.target.TargetInfo]:
        info = await self.connection.send(
            cdp.target.get_targets(), _is_update=True
        )
        return info

    async def update_targets(self):
        targets: list[cdp.target.TargetInfo]
        targets = await self._get_targets()
        for t in targets:
            for existing_tab in self.targets:
                existing_target = existing_tab.target
                if existing_target.target_id == t.target_id:
                    existing_tab.target.__dict__.update(t.__dict__)
                    break
            else:
                self.targets.append(
                    Connection(
                        (
                            f"ws://{self.config.host}:{self.config.port}"
                            f"/devtools/page"  # All types are "page"
                            f"/{t.target_id}"
                        ),
                        target=t,
                        browser=self,
                    )
                )
        await asyncio.sleep(0)

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if exc_type and exc_val:
            raise exc_type(exc_val)

    def __iter__(self):
        self._i = self.tabs.index(self.main_tab)
        return self

    def __reversed__(self):
        return reversed(list(self.tabs))

    def __next__(self):
        try:
            return self.tabs[self._i]
        except IndexError:
            del self._i
            raise StopIteration
        except AttributeError:
            del self._i
            raise StopIteration
        finally:
            if hasattr(self, "_i"):
                if self._i != len(self.tabs):
                    self._i += 1
                else:
                    del self._i

    def stop(self, deconstruct=False):
        if (
            not hasattr(sb_config, "_closed_connection_ids")
            or not isinstance(sb_config._closed_connection_ids, list)
        ):
            sb_config._closed_connection_ids = []
        connection_id = None
        with suppress(Exception):
            connection_id = self.connection.websocket.id.hex
        close_success = False
        try:
            if self.connection:
                if (
                    hasattr(self, "_main_loop")
                    and self._main_loop
                    and self._main_loop.is_running()
                ):
                    loop = self._main_loop
                else:
                    loop = asyncio.get_event_loop()
                for obj in (self, self.connection, getattr(
                    self.connection, "websocket", None)
                ):
                    if hasattr(obj, "loop"):
                        loop = obj.loop
                        break
                    if hasattr(obj, "_loop"):
                        loop = obj._loop
                        break
                if not loop:
                    with suppress(Exception):
                        loop = asyncio.get_event_loop_policy().get_event_loop()
                if loop.is_closed():
                    return
                if loop.is_running():
                    loop.create_task(self.connection.aclose())
                    logger.debug("Closed connection with create_task()")
                else:
                    loop.run_until_complete(self.connection.aclose())
                    logger.debug("Closed connection with run_until_complete()")
        except RuntimeError:
            if self.connection:
                try:
                    asyncio.run(self.connection.aclose())
                    logger.debug("Closed the connection using asyncio.run()")
                except Exception:
                    pass
        procs = []
        for _ in range(3):
            try:
                if connection_id not in sb_config._closed_connection_ids:
                    the_proc = psutil.Process(self._process.pid)
                    self._process.terminate()
                    procs.append(the_proc)
                    logger.debug(
                        "Terminated browser with pid %d successfully."
                        % self._process.pid
                    )
                    if connection_id:
                        sb_config._closed_connection_ids.append(connection_id)
                        close_success = True
                    break
            except (Exception,):
                try:
                    the_proc = psutil.Process(self._process.pid)
                    self._process.kill()
                    procs.append(the_proc)
                    logger.debug(
                        "Killed browser with pid %d successfully."
                        % self._process.pid
                    )
                    if connection_id:
                        sb_config._closed_connection_ids.append(connection_id)
                        close_success = True
                    break
                except (Exception,):
                    try:
                        if hasattr(self, "_process_pid") and self._process_pid:
                            os.kill(self._process_pid, 15)
                            try:
                                procs.append(psutil.Process(self._process_pid))
                            except Exception:
                                pass
                            logger.debug(
                                "Killed browser with pid %d "
                                "using signal 15 successfully."
                                % self._process_pid
                            )
                            if connection_id:
                                sb_config._closed_connection_ids.append(
                                    connection_id
                                )
                                close_success = True
                            break
                    except (TypeError,):
                        logger.info("TypeError", exc_info=True)
                        pass
                    except (PermissionError,):
                        logger.info(
                            "Browser already stopped, "
                            "or no permission to kill."
                        )
                        pass
                    except (ProcessLookupError,):
                        logger.info("ProcessLookupError")
                        break
                    except (Exception,):
                        raise
        self._process = None
        self._process_pid = None
        if procs:
            with suppress(Exception):
                gone, alive = psutil.wait_procs(procs, timeout=0.8)
                for p in gone:
                    logger.debug("Process has been terminated: %d." % p.pid)
                for p in alive:
                    logger.debug("Process is still alive: %d." % p.pid)
        if "loop" in locals() and loop and not loop.is_closed():
            with suppress(Exception):
                if not loop.is_running():
                    # Time to flush websocket closes and child watcher signals
                    loop.run_until_complete(asyncio.sleep(0.05))
                    # Cancel lingering tasks
                    pending = [
                        t for t in asyncio.all_tasks(loop) if not t.done()
                    ]
                    for task in pending:
                        task.cancel()
                    if pending:
                        loop.run_until_complete(
                            asyncio.gather(*pending, return_exceptions=True)
                        )
                    # Shutdown and close
                    loop.run_until_complete(loop.shutdown_asyncgens())
                    loop.close()
                    # Clear the closed loop from the thread policy
                    # so future tests get a fresh loop
                    asyncio.set_event_loop(asyncio.new_event_loop())
        if self.config.user_data_dir and not self.config.uses_custom_data_dir:
            for _ in range(3):
                try:
                    time.sleep(0.005)
                    if os.path.exists(self.config.user_data_dir):
                        time.sleep(0.005)
                        shutil.rmtree(self.config.user_data_dir)
                    break
                except Exception:
                    time.sleep(0.12)
        if (
            hasattr(sb_config, "_xvfb_users")
            and isinstance(sb_config._xvfb_users, int)
            and close_success
            and hasattr(sb_config, "_virtual_display")
            and sb_config._virtual_display
        ):
            sb_config._xvfb_users -= 1
            if sb_config._xvfb_users < 0:
                sb_config._xvfb_users = 0
        if (
            shared_utils.is_linux()
            and (
                hasattr(sb_config, "_virtual_display")
                and sb_config._virtual_display
                and hasattr(sb_config._virtual_display, "stop")
            )
            and sb_config._xvfb_users == 0
        ):
            try:
                sb_config._virtual_display.stop()
                sb_config._virtual_display = None
                sb_config.headless_active = False
            except AttributeError:
                pass
            except Exception:
                pass
        if (
            deconstruct
            and connection_id
            and connection_id in sb_config._closed_connection_ids
        ):
            sb_config._closed_connection_ids.remove(connection_id)
        if shared_utils.is_windows():
            default_unraisablehook = sys.unraisablehook

            def silence_pipe_destruction_errors(unraisable):
                exc_type = unraisable.exc_type
                exc_value = unraisable.exc_value
                exc_value_str = str(exc_value) if exc_value else ""
                if (
                    exc_type is ValueError
                    and "I/O operation on closed pipe" in exc_value_str
                ):
                    return
                if (
                    exc_type is RuntimeError
                    and "Event loop is closed" in exc_value_str
                ):
                    return
                default_unraisablehook(unraisable)

            sys.unraisablehook = silence_pipe_destruction_errors
            # Automatically restore Python's default behavior at program exit
            # (Looks like this isn't needed, but I'm saving it for reference)
            # atexit.register(
            #     lambda: setattr(
            #         sys, "unraisablehook", default_unraisablehook
            #     )
            # )

        # Custom user_data_dirs should be saved while temp ones are removed
        if os.path.exists("%s" % self.config.user_data_dir):
            logger.debug("%s still exists." % self.config.user_data_dir)
        else:
            logger.debug("%s was removed." % self.config.user_data_dir)

    def quit(self):
        self.stop()

    def __await__(self):
        # return ( asyncio.sleep(0)).__await__()
        return self.update_targets().__await__()

    def __del__(self):
        pass


__registered__instances__: set[Browser] = set()


class CookieJar:
    def __init__(self, browser: Browser):
        self._browser = browser

    async def get_all(
        self, requests_cookie_format: bool = False
    ) -> list[cdp.network.Cookie | http.cookiejar.Cookie]:
        """
        Get all cookies.
        :param requests_cookie_format: when True,
         returns python http.cookiejar.Cookie objects,
         compatible with requests library and many others.
        :type requests_cookie_format: bool
        """
        connection = None
        for _tab in self._browser.tabs:
            if getattr(_tab, "closed", None):
                continue
            connection = _tab
            break
        else:
            connection = self._browser.connection
        cookies = await connection.send(cdp.network.get_cookies())
        if requests_cookie_format:
            import requests.cookies

            return [
                requests.cookies.create_cookie(
                    name=c.name,
                    value=c.value,
                    domain=c.domain,
                    path=c.path,
                    expires=(
                        None
                        if (c.session or c.expires is None or c.expires <= 0)
                        else int(c.expires)
                    ),
                    secure=c.secure,
                )
                for c in cookies
            ]
        return cookies

    async def set_all(self, cookies: list[cdp.network.CookieParam]):
        """
        Set cookies.
        :param cookies: List of cookies
        """
        connection = None
        for _tab in self._browser.tabs:
            if getattr(_tab, "closed", None):
                continue
            connection = _tab
            break
        else:
            connection = self._browser.connection
        await connection.send(cdp.network.set_cookies(cookies))

    async def save(self, file: PathLike = ".session.dat", pattern: str = ".*"):
        """
        Save all cookies (or a subset, controlled by `pattern`)
        to a file to be restored later.
        :param file:
        :param pattern: regex style pattern string.
                any cookie that has a  domain, key or value field
                which matches the pattern will be included.
            default = ".*"  (all)
            Eg: the pattern "(cf|.com|nowsecure)" will include cookies which:
                - Have a string "cf" (cloudflare)
                - Have ".com" in them, in either domain, key or value field.
                - Contain "nowsecure"
        :type pattern: str
        """
        pattern = re.compile(pattern)
        save_path = pathlib.Path(file).resolve()
        connection = None
        for _tab in self._browser.tabs:
            if getattr(_tab, "closed", None):
                continue
            connection = _tab
            break
        else:
            connection = self._browser.connection
        cookies = await connection.send(cdp.network.get_cookies())
        # if not connection:
        #     return
        # if not connection.websocket:
        #     return
        # if connection.websocket.closed:
        #     return
        cookies = await self.get_all(requests_cookie_format=False)
        included_cookies = []
        for cookie in cookies:
            for match in pattern.finditer(str(cookie.__dict__)):
                logger.debug(
                    "Saved cookie for matching pattern '%s' => (%s: %s)"
                    % (pattern.pattern, cookie.name, cookie.value)
                )
                included_cookies.append(cookie)
                break
        pickle.dump(cookies, save_path.open("w+b"))

    async def load(self, file: PathLike = ".session.dat", pattern: str = ".*"):
        """
        Load all cookies (or a subset, controlled by `pattern`)
        from a file created by :py:meth:`~save_cookies`.
        :param file:
        :param pattern: Regex style pattern string.
               Any cookie that has a  domain, key,
               or value field which matches the pattern will be included.
            Default = ".*"  (all)
            Eg: the pattern "(cf|.com|nowsecure)" will include cookies which:
                - Have a string "cf" (cloudflare)
                - Have ".com" in them, in either domain, key or value field.
                - Contain "nowsecure"
        :type pattern: str
        """
        pattern = re.compile(pattern)
        save_path = pathlib.Path(file).resolve()
        cookies = pickle.load(save_path.open("r+b"))
        included_cookies = []
        connection = None
        for _tab in self._browser.tabs:
            if getattr(_tab, "closed", None):
                continue
            connection = _tab
            break
        else:
            connection = self._browser.connection
        for cookie in cookies:
            for match in pattern.finditer(str(cookie.__dict__)):
                included_cookies.append(cookie)
                logger.debug(
                    "Loaded cookie for matching pattern '%s' => (%s: %s)"
                    % (pattern.pattern, cookie.name, cookie.value)
                )
                break
        await connection.send(cdp.network.set_cookies(included_cookies))

    async def clear(self):
        """
        Clear current cookies.
        Note: This includes all open tabs/windows for this browser.
        """
        connection = None
        for _tab in self._browser.tabs:
            if getattr(_tab, "closed", None):
                continue
            connection = _tab
            break
        else:
            connection = self._browser.connection
        cookies = await connection.send(cdp.network.get_cookies())
        if cookies:
            await connection.send(cdp.storage.clear_cookies())


class HTTPApi:
    def __init__(self, addr: tuple[str, int]):
        self.host, self.port = addr
        self.api = "http://%s:%d" % (self.host, self.port)

    @classmethod
    def from_target(cls, target):
        ws_url = urllib.parse.urlparse(target.websocket_url)
        inst = cls((ws_url.hostname, ws_url.port))
        return inst

    async def get(self, endpoint: str):
        return await self._request(endpoint)

    async def post(self, endpoint, data):
        return await self._request(endpoint, data)

    async def _request(self, endpoint, method: str = "GET", data: dict = None):
        url = urllib.parse.urljoin(
            self.api, f"json/{endpoint}" if endpoint else "/json"
        )
        if data and method.lower() == "get":
            raise ValueError("GET requests cannot contain data")
        if not url:
            url = self.api + endpoint
        request = urllib.request.Request(url)
        request.method = method
        request.data = None
        if data:
            request.data = json.dumps(data).encode("utf-8")

        response = await asyncio.get_running_loop().run_in_executor(
            None, lambda: urllib.request.urlopen(request, timeout=10)
        )
        return json.loads(response.read())


atexit.register(deconstruct_browser)
