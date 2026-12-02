"""Shared cute English response helpers and kaomoji constants."""

HAPPY = "(≧▽≦)"
OK = "(๑˃ᴗ˂)ﻭ"
SAD = "(｡•́︿•̀｡)"
THINK = "(・・ ) ?"
SHY = "(⁄ ⁄•⁄ω⁄•⁄ ⁄)"
ANGRY = "(｀ε´)"
WAVE = "(＾▽＾)/"
SPARKLE = "✧･ﾟ"
LOVE = "(♡ˊ͈ ꒳ ˋ͈)"


def err(e: object) -> str:
    return f"Oopsie~ something went wrong {SAD}\n> `{e!s}`"


def need(what: str) -> str:
    return f"Hmm? Please give me {what} {THINK}"
