# SPDX-License-Identifier: AGPL-3.0-only
"""Signed agreements: terms of use for everyone, per-institution agreements for
people who work with institutions' data.

Host-only package (not a submodule): it reads the host ``User`` and the docs
module, and the camera-trap / PAM submodules notice it only through the ``User``
access helpers, which leave out institutions whose agreement is not signed.
See ``legal/README.md`` for the decisions behind it and ``core.py`` for the rule.
"""
from flask import Blueprint, g

agreements_bp = Blueprint('agreements', __name__)


@agreements_bp.url_value_preprocessor
def _pull_lang_code(endpoint, values):
    if values and 'lang_code' in values:
        g.lang_code = values.pop('lang_code')


@agreements_bp.url_defaults
def _add_lang_code(endpoint, values):
    if 'lang_code' not in values:
        values['lang_code'] = getattr(g, 'lang_code', None) or 'uk'


from . import models, routes  # noqa: E402,F401
