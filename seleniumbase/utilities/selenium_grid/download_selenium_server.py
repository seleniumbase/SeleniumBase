"""Downloads the Selenium Server JAR file and renames it."""
import os
import shutil
import sys
from urllib.error import HTTPError
from urllib.parse import urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, build_opener

SELENIUM_JAR = (
    "https://selenium-release.storage.googleapis.com"
    "/3.141/selenium-server-standalone-3.141.59.jar"
)
JAR_FILE = "selenium-server-standalone-3.141.59.jar"
RENAMED_JAR_FILE = "selenium-server-standalone.jar"
DIR_PATH = os.path.dirname(os.path.realpath(__file__))
FULL_EXPECTED_PATH = DIR_PATH + "/" + RENAMED_JAR_FILE
FULL_DOWNLOAD_PATH = os.getcwd() + "/" + RENAMED_JAR_FILE


class HTTPSRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        newurl = urljoin(req.full_url, newurl)
        if urlsplit(newurl).scheme.lower() != "https":
            message = "Only HTTPS redirects are allowed."
            raise HTTPError(
                req.full_url, code, message, headers, fp
            )
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def download_selenium_server():
    """Downloads the Selenium Server JAR file."""
    try:
        local_file = open(JAR_FILE, mode="wb")
        remote_file = build_opener(HTTPSRedirectHandler).open(SELENIUM_JAR)
        print("Downloading the Selenium Server JAR file...\n")
        local_file.write(remote_file.read())
        local_file.close()
        remote_file.close()
        print("Download Complete!")
    except Exception:
        raise Exception(
            "Error downloading the Selenium Server JAR file.\n"
            "Details: %s" % sys.exc_info()[1]
        )


def is_available_locally():
    return os.path.isfile(FULL_EXPECTED_PATH)


def main(force_download=True):
    if force_download or not is_available_locally():
        download_selenium_server()
        for filename in os.listdir("."):
            # If multiple copies exist, keep only the latest and rename it.
            if filename.startswith("selenium-server-standalone-"):
                shutil.move(filename, RENAMED_JAR_FILE)
                if FULL_DOWNLOAD_PATH != FULL_EXPECTED_PATH:
                    shutil.move(RENAMED_JAR_FILE, FULL_EXPECTED_PATH)
        print("%s\n" % FULL_EXPECTED_PATH)


if __name__ == "__main__":
    main()
