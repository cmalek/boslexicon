Quickstart Guide
================

Prerequisites
-------------

- Python 3.11 or later
- ``boslexicon`` installed. See :doc:`/overview/installation`.

The raw lexicon is ``data/oe_bt.txt`` in the repository. A record is one line,
``key@body@key``.

See the installed commands
--------------------------

.. code-block:: bash

    boslexicon --help
    boslexicon version
    boslexicon settings
    boslexicon --output json settings
    boslexicon reconcile resolve --help
    boslexicon reconcile link-entries --help
    boslexicon reconcile review --help

``version`` always prints a Rich table. ``settings`` follows ``--output``:
``table`` (the default), ``json``, or ``text``.

``reconcile resolve FLAG`` contacts bosworthtoller.com. ``reconcile
link-entries FLAG`` links the ledger rows to entry pages already cached,
without a request. ``reconcile review FLAG`` contacts the site only when
you press ``F5``. Run them in that order: ``resolve``, ``link-entries``,
``review``. The flags and the workflow are in
:doc:`/overview/command_reconcile`.

``--verbose`` on ``settings`` adds a line with the number of settings.
``--quiet`` suppresses console output for that invocation.

Configuration
-------------

Defaults are enough to print the version and the settings. To change a stored
setting, see :doc:`/overview/configuration`. The file the loader reads is
``~/.boslexicon.toml`` or ``./.boslexicon.toml``, not ``~/.boslexicon.conf``.

Next Steps
----------

1. :doc:`/overview/usage` for ``version`` and ``settings``.
2. :doc:`/overview/command_reconcile` for ``reconcile resolve``,
   ``reconcile link-entries``, and ``reconcile review``.
3. :doc:`/overview/configuration` for settings files.
