"""Solve Wordle with SeleniumBase."""
import ast
import random
import requests
from seleniumbase import BaseCase


class WordleTests(BaseCase):
    word_list = []

    def initialize_word_list(self):
        txt_file = "https://seleniumbase.github.io/cdn/txt/wordle_words.txt"
        word_string = requests.get(txt_file, timeout=3).text
        self.word_list = ast.literal_eval(word_string)

    def modify_word_list(self, word, letter_status):
        new_word_list = []
        correct_letters = []
        present_letters = []
        for i in range(len(word)):
            if letter_status[i] == "correct":
                correct_letters.append(word[i])
                for w in self.word_list:
                    if w[i] == word[i]:
                        new_word_list.append(w)
                self.word_list = new_word_list
                new_word_list = []
        for i in range(len(word)):
            if letter_status[i] == "present":
                present_letters.append(word[i])
                for w in self.word_list:
                    if word[i] in w and word[i] != w[i]:
                        new_word_list.append(w)
                self.word_list = new_word_list
                new_word_list = []
        for i in range(len(word)):
            if letter_status[i] == "absent":
                if (
                    word[i] not in correct_letters
                    and word[i] not in present_letters
                ):
                    for w in self.word_list:
                        if word[i] not in w:
                            new_word_list.append(w)
                else:
                    for w in self.word_list:
                        if word[i] != w[i]:
                            new_word_list.append(w)
                self.word_list = new_word_list
                new_word_list = []

    def test_wordle(self):
        if self.headless:
            self.goto_if_not_url("about:blank")
            self.skip("Skip this test in headless mode!")
        if not self.ad_block_on:
            self.get_new_driver(ad_block_on=True)
        self.goto("https://www.nytimes.com/games/wordle/index.html")
        self.sleep(0.5)
        self.click_if_visible("button.purr-blocker-card__button", timeout=1)
        self.sleep(0.4)
        self.click_if_visible('button:contains("Play")', timeout=2)
        self.sleep(0.4)
        self.click_if_visible('button[class*="Skip-module"]', timeout=4)
        self.sleep(0.2)
        self.click_if_visible('svg[data-testid="icon-close"]', timeout=2)
        self.sleep(0.2)
        self.remove_elements('div[class*="Ad-module]')
        self.sleep(1)
        self.initialize_word_list()
        random.seed()
        word = random.choice(self.word_list)
        num_attempts = 0
        found_word = False
        self.click_if_visible('[data-testid*="editor-welcome"]', timeout=1.5)
        self.wait_for_element('button[data-key]')
        self.sleep(0.5)
        self.click_if_visible('[data-testid*="editor-welcome"]', timeout=1)
        for attempt in range(6):
            num_attempts += 1
            if len(self.word_list) == 0:
                self.fail("Today's word was not found in my dictionary!")
            word = random.choice(self.word_list)
            letters = []
            for letter in word:
                letters.append(letter)
                button = 'button[data-key="%s"]' % letter
                self.click(button)
                self.sleep(0.2)
            button = 'button[class*="oneAndAHalf"]'
            self.click(button)
            self.sleep(0.2)
            row = (
                'div[class*="Board"] div[class*="Row-module"]:nth-of-type(%s) '
                % num_attempts
            )
            tile = row + 'div:nth-child(%s) div[class*="module_tile__"]'
            self.wait_for_element(tile % "5" + '[data-state$="t"]')
            self.wait_for_element(tile % "5" + '[data-animation="idle"]')
            letter_status = []
            for i in range(1, 6):
                letter_eval = self.get_attribute(tile % str(i), "data-state")
                letter_status.append(letter_eval)
            if letter_status.count("correct") == 5:
                found_word = True
                break
            self.word_list.remove(word)
            self.modify_word_list(word, letter_status)
            self.sleep(0.2)

        self.save_screenshot_to_logs()
        if found_word:
            print('\nWord: "%s"\nAttempts: %s' % (word.upper(), num_attempts))
        else:
            print('Final guess: "%s" (Not the correct word!)' % word.upper())
            self.fail("Unable to solve for the correct word in 6 attempts!")
        self.sleep(3)


if __name__ == "__main__":
    from pytest import main
    main([__file__, "-s", "--ad-block"])
