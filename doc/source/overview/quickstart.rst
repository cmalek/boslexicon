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

``version`` always prints a Rich table. ``settings`` follows ``--output``:
``table`` (the default), ``json``, or ``text``.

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
2. :doc:`/overview/command_reconcile` for ``reconcile resolve`` and
   ``reconcile review``.
3. :doc:`/overview/configuration` for settings files.
