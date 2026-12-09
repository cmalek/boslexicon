Installation
============

This guide covers how to install the ``boslexicon`` package.

Prerequisites
-------------

- Python 3.11 or later
- `uv <https://docs.astral.sh/uv/>`_, `pip <https://pip.pypa.io/en/stable/>`_, or `pipx <https://pipx.pypa.io/stable/>`_

Installation Methods
--------------------

From PyPI with ``pip``
^^^^^^^^^^^^^^^^^^^^^^

.. code-block:: bash

    pip install boslexicon
    boslexicon version

From PyPI with ``uv``
^^^^^^^^^^^^^^^^^^^^^

.. code-block:: bash

    uv tool install boslexicon
    boslexicon version

From PyPI with ``pipx``
^^^^^^^^^^^^^^^^^^^^^^^

.. code-block:: bash

    pipx install boslexicon
    boslexicon version

From Source
^^^^^^^^^^^

.. code-block:: bash

    git clone https://github.com/cmalek/boslexicon.git
    cd boslexicon
    uv sync
    uv run boslexicon version

Verification
------------

.. code-block:: shell

    boslexicon version
    boslexicon settings

``version`` prints a table of the ``boslexicon``, ``click``, ``rich``, and
``pydantic`` versions. ``settings`` prints the loaded settings.

Configuration
-------------

See :doc:`configuration` for the settings file and environment variables.

Getting Help
------------

.. code-block:: bash

    boslexicon --help
    boslexicon version --help
    boslexicon settings --help
    boslexicon reconcile --help
