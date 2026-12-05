# Sample multi-session interaction

The following is a representative run with the default extractive generator.
The generated session ID is shown for illustration; memory IDs are assigned by
the local SQLite database.

## Session 1

```text
> /remember The launch review is on 18 June. The owner is Amara.
agent> Saved 1 new memory chunk(s).
> I prefer concise answers.
agent> I don't have a relevant long-term memory for that yet. Your saved session preferences are: response_style: concise answers.
> /quit
```

The fact is stored in the shared long-term memory table. The preference and
messages belong only to this session.

## Session 2 (new process, same database)

```text
Session: 42d0d716-9849-4bf1-8d1c-12b7a44d3471
> When is the launch review and who owns it?
agent> The launch review is on 18 June. The owner is Amara.

Source: [M1] session:previous-session-id
```

The second session has no previous conversation history. The answer is
retrieved from persistent long-term memory, with a visible memory ID and source.
In an actual run the exact IDs and source session identifier depend on the
database contents.
