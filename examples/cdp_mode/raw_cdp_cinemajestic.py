from seleniumbase import sb_cdp
from seleniumbase import decorators

with decorators.print_runtime():
    sb = sb_cdp.Chrome()
    sb.goto("www.cinemajestic.nl/film-overzicht/alle-films")
    sb.assert_title_contains("Cinemajestic")
    sb.assert_element_present("a.movietitle > span")
    sb.sleep(1.5)
    soup = sb.get_beautiful_soup()
    items = soup.select("a.movietitle > span")
    for item in items:
        title = item.get_text().strip().replace("\n", " ")
        print(title)
    sb.quit()
