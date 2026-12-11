"""
The decision about an example the site gives no language tag.

bosworthtoller.com omits the language tag on some Old English quotations
but also on some that are not Old English. :class:`UntaggedDecision` says
whether the parser spells the example's plain runs with macrons.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict


class UntaggedTreatment(StrEnum):
    """How the plain runs of an untagged example are spelled."""

    #: Read as Old English: acutes become macrons.
    CONVERT = "convert"
    #: Not Old English: the runs keep the page's spelling.
    KEEP = "keep"
    #: Old English outside square brackets, which hold a foreign-language
    #: aside: only the text outside the brackets is converted.
    OUTSIDE_BRACKETS = "outside_brackets"


class UntaggedDecision(BaseModel):
    """The treatment of one untagged example and why."""

    #: Pydantic settings: instances cannot be changed after construction.
    model_config = ConfigDict(frozen=True)

    #: How the example's plain runs are spelled.
    treatment: UntaggedTreatment
    #: Why, such as ``language label 'Icel.'`` or ``attributed to Orm. (me)``.
    reason: str
