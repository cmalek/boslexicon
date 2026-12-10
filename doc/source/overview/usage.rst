Using the Command Line Interface
================================

The installed commands are ``version``, ``settings``, and ``reconcile``. See
:doc:`/overview/command_reconcile` for the ``reconcile resolve``,
``reconcile link-entries``, and ``reconcile review`` commands.

Getting Help
------------

.. code-block:: bash

    boslexicon --help
    boslexicon version --help
    boslexicon settings --help
    boslexicon reconcile --help
    boslexicon reconcile resolve --help
    boslexicon reconcile link-entries --help
    boslexicon reconcile review --help

Command Structure
-----------------

.. code-block:: bash

    boslexicon [global-options] <command>

Global Options
--------------

These options are on the top-level group:

.. code-block:: bash

    boslexicon --verbose settings
    boslexicon --quiet settings
    boslexicon --config-file /path/to/config.toml settings
    boslexicon --output json settings
    boslexicon --output table settings
    boslexicon --output text settings

``--output`` chooses how ``settings`` prints. It does not change the stored
``default_output_format``. ``version`` ignores ``--output`` and always prints
a Rich table.

``--config-file`` must name a file that exists. It is read before settings
are loaded. See :doc:`/overview/configuration`.

``version``
-----------

Print the versions of ``boslexicon``, ``click``, ``rich``, and ``pydantic``.

.. code-block:: bash

    boslexicon version

``settings``
------------

Print every field of the loaded settings. There is no ``settings show``
subcommand. The command itself prints the settings.

.. code-block:: bash

    boslexicon settings
    boslexicon --output json settings
    boslexicon --output text settings
    boslexicon --verbose settings

- **table**, the default: a Rich table with the setting name and the value.
- **json**: one JSON object.
- **text**: one ``name: value`` block per setting.
- **--verbose**: after the settings, a line with how many settings were printed.

``app_name`` and ``app_version`` are frozen. A configuration file cannot
change them.

Output of ``settings``
----------------------

The stored fields are:

- ``app_name``: ``boslexicon``
- ``app_version``: ``0.1.0``
- ``default_output_format``: ``table``, ``json``, or ``text``
- ``enable_colors``: boolean, default ``true``
- ``quiet_mode``: boolean, default ``false``
- ``log_level``: ``DEBUG``, ``INFO``, ``WARNING``, or ``ERROR``
- ``log_file``: a path, or ``null``
- ``bosworth_toller_user_agent``: the ``User-Agent`` sent to
  bosworthtoller.com, default ``Mozilla/5.0 (wyrdcraeft research; polite
  crawl)``
- ``bosworth_toller_wait_seconds``: seconds to wait after each request,
  default ``6``
- ``bosworth_toller_cache_dir``: the entry-page cache directory, default
  ``reconcile/cache`` at the repository root, gitignored. A relative path
  is resolved from the repository root, not from the current directory.

``settings`` displays these values. The current commands take their quiet
flag, verbose flag, and print format from the command line, not from
``quiet_mode``, ``enable_colors``, ``log_level``, or ``log_file``.

``reconcile resolve`` and ``reconcile review`` also take ``--data-file``
and ``--state-dir``; ``reconcile link-entries`` takes only ``--state-dir``. See :doc:`/overview/command_reconcile`.

Configuration
-------------

See :doc:`/overview/configuration`.
