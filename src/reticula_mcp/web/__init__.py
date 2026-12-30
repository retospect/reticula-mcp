"""The public web pages: what Reticule is, how to connect, the public hubs.

Server-rendered HTML with no cookies or forms. Only /connect has JavaScript,
for its optional copy buttons. The only data shown is /hubs, from ``public_nodes()``
(migration 0354): titles and ids of hubs their owners made public and of the
owner's own notes in them. Every value is escaped (``html.escape``), and every
page carries a strict Content-Security-Policy.
"""
