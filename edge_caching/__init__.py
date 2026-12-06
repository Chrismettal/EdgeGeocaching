"""Edge Caching: a Groundspeak ``.loc`` cache list in, saved locations out, over MTP.

Modules: :mod:`edge_caching.loc` (a cache list), :mod:`edge_caching.device`
(the current state, over libmtp), :mod:`edge_caching.fit` (the file on the unit),
:mod:`edge_caching.sync` (the table of rows and the file it renders),
:mod:`edge_caching.backups` (the files kept so a previous set of saved locations
can be sent back) and :mod:`edge_caching.gui` (the table and the confirmation
gate). See ``AGENTS.md`` for the measurements this code is written against.
"""

__version__ = "0.1.0"
