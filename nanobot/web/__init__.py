"""Locator for optional embedded web UI assets.

This package ships no frontend bundle: ``nanobot.channels.manager``
probes ``dist/`` here and treats a missing directory as "no embedded
frontend". Dropping a locally built bundle into ``dist/`` is enough for the
gateway to serve it; nothing in this repository creates or refreshes it.
"""
