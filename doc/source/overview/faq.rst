Frequently Asked Questions
==========================

What is boslexicon?
-------------------

``boslexicon`` is the command-line tool for the raw Bosworth-Toller file
``data/oe_bt.txt``. A record is one line, ``key@body@key``. The installed
commands are ``version``, ``settings``, and ``reconcile``.

How do I install it?
--------------------

See :doc:`installation`. Python 3.11 or later is required.

The ``boslexicon`` command is not found
---------------------------------------

The install location is not on ``PATH``. Open a new terminal. For a ``uv``
or ``pipx`` install, confirm that tool's bin directory is on ``PATH``. From
a source checkout, run ``uv run boslexicon version``.

How do I see the current settings?
----------------------------------

.. code-block:: bash

    boslexicon settings
    boslexicon --output json settings
    boslexicon --output text settings

There is no ``settings show`` subcommand.

How do I change the output format?
----------------------------------

``--output`` changes how ``settings`` prints for that invocation:

.. code-block:: bash

    boslexicon --output json settings
    boslexicon --output table settings
    boslexicon --output text settings

``version`` always prints a Rich table. To change the stored
``default_output_format``, set it in the TOML file. See
:doc:`configuration`.

What does ``--verbose`` print?
------------------------------

On ``settings``, ``--verbose`` adds a line with the number of settings after
the table, JSON, or text.

What does ``--quiet`` do?
-------------------------

``--quiet`` suppresses console output for that invocation. The stored
``quiet_mode`` field is separate. ``settings`` will display it, and the
current commands do not read it in place of ``--quiet``.

Where is the configuration file?
--------------------------------

The loader reads one of these, and the last one that exists wins:

- ``/etc/boslexicon.toml``
- ``~/.boslexicon.toml``
- ``./.boslexicon.toml``
- the file given to ``--config-file``

.. code-block:: bash

    boslexicon --config-file ./.boslexicon.toml settings

See :doc:`configuration` for the fields and for the rule that a found file
is not overridden by environment variables.

What are the flags in ``oe_bt.txt``?
------------------------------------

``UNCERTAIN``, ``ILLEGIBLE``, ``ILLIGIBLE``, ``ILLEGABLE``, ``GREEK``, and
``HEBREW`` mark a printed character or word that was not recovered. A flag
is not a needs-review mark.

``boslexicon reconcile resolve FLAG`` writes a gap only when the copies on
bosworthtoller.com agree, and records every other occurrence in the
manual-fix ledger. ``boslexicon reconcile link-entries FLAG`` then links
those rows to the entry pages already cached, without a request.
``boslexicon reconcile review FLAG`` is the screen for those rows. It fetches only when you press ``F5``. A later ``resolve`` of the same flag skips
rows that are still in the ledger. The commands are described in
:doc:`command_reconcile` and specified in
:doc:`/adr/0002-resolve-flags-by-a-main-run-and-a-manual-fix-ledger`.

How do I report a bug?
----------------------

Include the command, the full error, the operating system, the Python
version, and the ``boslexicon`` version from ``boslexicon version``.
