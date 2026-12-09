Configuration
=============

``boslexicon`` loads settings from one TOML file, or from environment
variables when no file is found. ``app_name`` and ``app_version`` are frozen
and stay ``boslexicon`` and ``0.1.0``.

Which file is read
------------------

The loader keeps the last file that exists in this list:

1. ``/etc/boslexicon.toml``, or ``%PROGRAMDATA%\\boslexicon.toml`` on Windows
2. ``~/.boslexicon.toml``
3. ``./.boslexicon.toml``, in the current directory, with the leading dot
4. The file named by ``BOSLEXICON_CONFIG_FILE`` or by ``--config-file``

``--config-file`` sets ``BOSLEXICON_CONFIG_FILE`` before settings load. The
path has to exist.

Only that one file is applied. A later file replaces an earlier one. There
is no merge. ``~/.boslexicon.conf`` and ``./boslexicon.toml`` are not read.

When a file is found, that file is the settings source. ``BOSLEXICON_*``
environment variables do not override it. When no file is found, those
environment variables override the defaults.

File format
-----------

.. code-block:: toml

    default_output_format = "table"
    enable_colors = true
    quiet_mode = false
    log_level = "INFO"
    log_file = ""

Use ``true`` and ``false``, not ``True`` and ``False``.

Stored fields
-------------

- **default_output_format**: ``table``, ``json``, or ``text``. Default ``table``.
- **enable_colors**: boolean. Default ``true``.
- **quiet_mode**: boolean. Default ``false``.
- **log_level**: ``DEBUG``, ``INFO``, ``WARNING``, or ``ERROR``. Default ``INFO``.
- **log_file**: path or empty. Default none.
- **bosworth_toller_user_agent**: the ``User-Agent`` header sent to
  bosworthtoller.com. Default ``Mozilla/5.0 (wyrdcraeft research; polite
  crawl)``.
- **bosworth_toller_wait_seconds**: seconds to wait after each request to
  bosworthtoller.com. Default ``6``.
- **bosworth_toller_cache_dir**: directory for cached bosworthtoller.com
  entry pages. Default ``reconcile/cache``, at the repository root and
  gitignored. A relative path is resolved from the repository root, not
  from the current directory.
- **app_name**: frozen, ``boslexicon``.
- **app_version**: frozen, ``0.1.0``.

``boslexicon settings`` prints these fields. The running command takes
``--quiet``, ``--verbose``, and ``--output`` from the command line.

Environment variables
---------------------

The prefix is ``BOSLEXICON_``. These apply when no configuration file is found.

- ``BOSLEXICON_DEFAULT_OUTPUT_FORMAT``
- ``BOSLEXICON_ENABLE_COLORS``
- ``BOSLEXICON_QUIET_MODE``
- ``BOSLEXICON_LOG_LEVEL``
- ``BOSLEXICON_LOG_FILE``
- ``BOSLEXICON_CONFIG_FILE``, the explicit file path
- ``BOSLEXICON_BOSWORTH_TOLLER_USER_AGENT``
- ``BOSLEXICON_BOSWORTH_TOLLER_WAIT_SECONDS``
- ``BOSLEXICON_BOSWORTH_TOLLER_CACHE_DIR``

Names are case-insensitive. ``boslexicon_default_output_format`` is the same
variable as ``BOSLEXICON_DEFAULT_OUTPUT_FORMAT``.

``--user-agent``, ``--wait``, and ``--cache-dir`` on the ``reconcile`` group
override ``bosworth_toller_user_agent``, ``bosworth_toller_wait_seconds``,
and ``bosworth_toller_cache_dir`` for that invocation. See
:doc:`command_reconcile`.

Command-line options
--------------------

.. code-block:: bash

    boslexicon --config-file ./.boslexicon.toml settings
    boslexicon --output json settings
    boslexicon --quiet settings
    boslexicon --verbose settings

``--output`` selects the print format of ``settings`` for that invocation.
It does not write ``default_output_format``.
