"""
Pure functions that resolve flag tokens (``UNCERTAIN``, ``ILLEGIBLE``, and the
like) in ``data/oe_bt.txt`` against bosworthtoller.com.

See :doc:`/adr/0002-resolve-flags-by-a-main-run-and-a-manual-fix-ledger` for
the decision this package implements.
"""
from __future__ import annotations
