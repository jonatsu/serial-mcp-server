# Security Policy

## Report a vulnerability privately

Do not open a public issue for a suspected vulnerability. Report it through GitHub's private vulnerability reporting\
instead: open the repository's [Security tab](https://github.com/jonatsu/serial-mcp-server/security) and choose\
**Report a vulnerability**. The report stays private until an advisory is published.

Include:

- the version, from `pip show serial-mcp-server` or the release you installed, or the commit;
- the steps or the tool calls that reproduce it, and the settings involved, such as `SERIAL_MCP_PLUGINS` or the data\
  directory;
- what an attacker gains, and what they need first;
- any workaround you know.

## What counts

The server treats the agent as untrusted and enforces its limits itself. A report is a vulnerability when those limits\
fail, for example:

- reading or writing a file outside the data directories the server confines tools to;
- loading or running a plugin that `SERIAL_MCP_PLUGINS` does not allow;
- a trace, log, or result file exposing write payloads or script variables that the settings say to leave out, or being\
  readable by other users;
- crashing or hanging the server through tool arguments.

An agent harming a device with writes it was allowed to send is not a vulnerability: the server does not make a device\
safe from the agent, and the MCP client's approval prompts are the control over writes. [Project goals](docs/goals.md)\
state this scope.

## What happens next

Support is best effort, and there is no fixed response time. A confirmed vulnerability is fixed in a new release, and\
the advisory is published with it. Only the latest release receives fixes.
