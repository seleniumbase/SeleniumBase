import asyncio
from seleniumbase import cdp_driver
from seleniumbase import decorators


async def main():
    url = "www.cinemajestic.nl/film-overzicht/alle-films"
    driver = await cdp_driver.start_async()
    page = await driver.get(url)
    movie_title = "a.movietitle > span"
    await page.find(movie_title)
    for i in range(8):
        await page.scroll_down(25)
        await page.sleep(0.2)
    posts = await page.select_all(movie_title)
    print(await page.get_title())
    print('*** Movies coming soon:')
    for post in posts:
        print("* " + post.text)
    driver.quit()


if __name__ == "__main__":
    with decorators.print_runtime():
        asyncio.run(main())
