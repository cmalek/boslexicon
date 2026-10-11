.. _runbook__post_cookiecutter_steps:

Post-cookiecutter Steps
=======================

After the cookiecutter hook finishes, the generated project should already have:

- ``graphify-out/`` created via ``make graphify-bare``
- ``.venv/`` created with dependencies installed
- tests passing via ``pytest``
- docs normalized via ``rstbuddy``
- a local git repository with an initial commit and ``0.1.0`` tag


When you are ready to publish upstream
--------------------------------------

Create the upstream GitHub repository and push the initial commit and tag:

1. Browse to ``https://github.com/cmalek
2. Click the ``New`` button to create a new repository.
3. Enter the repository name and click the ``Create repository`` button.
4. Run the following commands from the project root:

.. code-block:: shell

    git remote add origin https://github.com/cmalek/boslexicon.git
    git push -u --tags origin master

ReadTheDocs Setup
-----------------

1. Browse to ``https://readthedocs.org/``
2. Login with your readthedocs account.
3. Click the ``Add Project`` button.
4. If "Configure Automatically" is selected, search for the repository name and select it.


