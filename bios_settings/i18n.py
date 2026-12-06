"""The language of the messages: English, or French.

Messages are written in English in the code, wrapped in _(). In French, _() looks them up
in fr.MESSAGES; a message missing there stays in English (a test checks that none is).
Placeholders use str.format names, so that a translation can move them:

    _('{n} settings exported to {path}').format(n=n, path=path)
"""
import os

from . import fr

_language = 'en'


def choose(language=None):
    """Sets the language: `language` if given (en, fr), else BIOS_SETTINGS_LANG, else the
    locale (LANGUAGE, LC_ALL, LC_MESSAGES, LANG). Anything but French means English."""
    global _language
    if not language:
        for name in ('BIOS_SETTINGS_LANG', 'LANGUAGE', 'LC_ALL', 'LC_MESSAGES', 'LANG'):
            if os.environ.get(name):
                language = os.environ[name]
                break
    _language = 'fr' if (language or '').lower().startswith('fr') else 'en'
    return _language


def language():
    return _language


def _(text):
    """The message in the chosen language."""
    if _language == 'fr':
        return fr.MESSAGES.get(text, text)
    return text
