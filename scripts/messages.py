"""Messages to the maintainer (it, en) and context lines for the session (English)."""

USER = {
    "it": {
        "pending": "Passaggio pronto: scrivi /clear e poi /migrate.",
        "pending_desktop": "Passaggio pronto: apri una nuova sessione in questa cartella e scrivi "
                           "/migrate {name}.",
        "big": "Questa sessione pesa {mb} MB: /handoff, /clear, /migrate.",
        "big_desktop": "Questa sessione pesa {mb} MB: /handoff, poi una nuova sessione nella stessa "
                       "cartella e /migrate {name}.",
        "night": "Questa sessione pesa {mb} MB: prima della notte /handoff, /clear, /migrate, "
                 "poi ripeti il comando.",
        "night_desktop": "Questa sessione pesa {mb} MB: prima della notte /handoff, poi una nuova "
                         "sessione nella stessa cartella e /migrate {name}, poi ripeti il comando.",
        "waiting": "Passaggio in attesa per {name}: scrivi {cmd}.",
        "mode": "Questa sessione è in modalità {mode}: di notte ogni richiesta di permesso la "
                "ferma fino al mattino. Passa alla modalità auto prima di andare.",
        "windows_open": "La sessione {name} (pid {pid}) è ancora aperta e su Windows non si può "
                        "chiudere da qui: chiudila tu, poi scrivi di nuovo /migrate {name}.",
    },
    "en": {
        "pending": "Handoff ready: type /clear and then /migrate.",
        "pending_desktop": "Handoff ready: start a new session in this folder and type "
                           "/migrate {name}.",
        "big": "This session weighs {mb} MB: /handoff, /clear, /migrate.",
        "big_desktop": "This session weighs {mb} MB: /handoff, then a new session in the same "
                       "folder and /migrate {name}.",
        "night": "This session weighs {mb} MB: before the night run /handoff, /clear, /migrate, "
                 "then repeat the command.",
        "night_desktop": "This session weighs {mb} MB: before the night run /handoff, then a new "
                         "session in the same folder and /migrate {name}, then repeat the command.",
        "waiting": "Handoff waiting for {name}: type {cmd}.",
        "mode": "This session is in {mode} mode: at night every permission request stops it until "
                "the morning. Switch to auto mode before you go.",
        "windows_open": "The session {name} (pid {pid}) is still open and cannot be closed from "
                        "here on Windows: close it yourself, then type /migrate {name} again.",
    },
}

CTX = {
    "warn": "The transcript of this session is {mb} MB. Close the item under way, run /handoff "
            "at the next pause, and start no new item in this conversation.",
    "night": "The transcript of this session is {mb} MB. Do not start the unattended run in this "
             "conversation; tell the maintainer why: he must /handoff, /clear, /migrate first.",
    "night_desktop": "The transcript of this session is {mb} MB. Do not start the unattended run in "
                     "this conversation; tell the maintainer why: he must /handoff, then start a "
                     "new session in the same folder and type /migrate {name} first.",
    "mode": "The permission mode of this session is {mode}: at night every permission request "
            "would stop it. Do not start the unattended run until the mode is changed to auto.",
    "ceiling": "The transcript of this session is {mb} MB, over the unattended ceiling. Park the "
               "queue at the next release point, write the handoff and the report.",
    "waiting": "A pending handoff exists for {name}. The maintainer will type {cmd}.",
    "busy": "The session called {name} (pid {pid}) is busy or waiting, so the name was not moved "
            "to this one. The maintainer closes the old session or waits, then types "
            "/migrate {name} again.",
    "pending": "A handoff for this session is already written; the maintainer will /clear and "
               "/migrate. Finish the turn and start no new item.",
    "pending_desktop": "A handoff for this session is already written; the maintainer will start "
                       "a new session in the same folder and type /migrate {name}. Finish the "
                       "turn and start no new item.",
    "windows_open": "The session called {name} (pid {pid}) is still open. On Windows the hook "
                    "cannot stop it without killing it, so the name was not moved to this one. "
                    "The maintainer closes it, then types /migrate {name} again.",
    "unverified": "The session called {name} (pid {pid}) could not be verified as still running "
                  "(its registry file has no procStart), so the name was not moved to this one. "
                  "The maintainer closes it, then types /migrate {name} again.",
    "stuck": "The session called {name} (pid {pid}) did not stop after SIGTERM, so the name was "
             "not moved to this one. The maintainer closes it, then types /migrate {name} again.",
}


def is_desktop(entrypoint):
    """True for the Claude desktop app's sessions (`claude-desktop`, `claude-desktop-3p`)."""
    return isinstance(entrypoint, str) and entrypoint.startswith("claude-desktop")


def _pick(table, key, desktop):
    return table[key + "_desktop"] if desktop and key + "_desktop" in table else table[key]


def user(lang, key, desktop=False, **kw):
    return _pick(USER.get(lang, USER["en"]), key, desktop).format(**kw)


def ctx(key, desktop=False, **kw):
    return _pick(CTX, key, desktop).format(**kw)
