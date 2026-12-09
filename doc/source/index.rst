===========
boslexicon
===========

.. toctree::
   :maxdepth: 2
   :caption: Getting Started
   :hidden:

   overview/installation
   overview/quickstart

.. toctree::
   :maxdepth: 2
   :caption: User Guide
   :hidden:

   overview/usage
   overview/command_reconcile
   overview/configuration
   overview/faq

.. toctree::
   :maxdepth: 2
   :caption: Development
   :hidden:

   runbook/contributing
   runbook/coding_standards

.. toctree::
   :maxdepth: 2
   :caption: Reference
   :hidden:

   changelog

.. toctree::
   :maxdepth: 2
   :caption: Decisions
   :hidden:

   adr/index

Current version is |release|.

``boslexicon`` is the command-line tool for the raw Bosworth-Toller file
``data/oe_bt.txt``. A record is one line, ``key@body@key``. The file has
58,163 lines. bosworthtoller.com is the authority for a printed reading.

The installed commands are ``version``, ``settings``, and ``reconcile``.
``reconcile`` is described in :doc:`/overview/command_reconcile` and
specified in :doc:`/adr/0002-resolve-flags-by-a-main-run-and-a-manual-fix-ledger`.

Getting Started
---------------

1. **Installation**: :doc:`/overview/installation`
2. **Quick Start**: :doc:`/overview/quickstart`
3. **Commands**: :doc:`/overview/usage`
4. **Configuration**: :doc:`/overview/configuration`
5. **FAQ**: :doc:`/overview/faq`

For developers, see :doc:`/runbook/contributing` and
:doc:`/runbook/coding_standards`.

Requirements
------------

- Python 3.11 or later
