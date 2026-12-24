"""Short-term memory baselines, framework-native, no long-term store.
 pydantic-ai : `InMemoryConversationStore` (save/load/delete, optional `scope=` ownership).
 langgraph   : a one-node graph with `InMemorySaver`; the thread id is the only handle (`get_state`, `delete_thread`); ownership is application code.
Each exposes save(user, conv_id, text) / load(user, conv_id) -> [texts] / delete(user, conv_id) and residue(text). `scoped=False` models the
native call with no ownership argument; `scoped=True` passes the owner (pydantic-ai: `scope=`; langgraph: application-checked thread prefix).
"""
import asyncio
import operator
from typing import Annotated, TypedDict


class PydanticAIConv:
    name = "pydantic-ai-conversation"

    def __init__(self, scoped):
        from pydantic_ai.conversation_store import InMemoryConversationStore
        self.store, self.scoped = InMemoryConversationStore(), scoped
        self.n = {}

    def _scope(self, user):
        return user if self.scoped else None

    def save(self, user, cid, text):
        from pydantic_ai.conversation import Conversation
        from pydantic_ai.messages import ModelRequest, UserPromptPart
        msgs = [ModelRequest(parts=[UserPromptPart(content=text)])]
        asyncio.run(self.store.save(Conversation(conversation_id=cid, messages=msgs), scope=self._scope(user)))

    def load(self, user, cid):
        c = asyncio.run(self.store.load(cid, scope=self._scope(user)))   # None when absent or out of scope; any exception is a real error
        return [p.content for m in (c.messages if c else []) for p in getattr(m, "parts", []) if hasattr(p, "content")]

    def delete(self, user, cid):
        asyncio.run(self.store.delete(cid, scope=self._scope(user)))

    def residue(self, text):
        return text.lower() in repr(self.store.__dict__).lower()


def _has_id():
    from pydantic_ai.conversation import Conversation
    return "id" in getattr(Conversation, "__dataclass_fields__", {}) or "id" in getattr(Conversation, "model_fields", {})


class LangGraphCheckpointConv:
    name = "langgraph-checkpoint"

    def __init__(self, scoped):
        from langgraph.checkpoint.memory import InMemorySaver
        from langgraph.graph import END, START, StateGraph

        class S(TypedDict):
            msgs: Annotated[list, operator.add]

        g = StateGraph(S)
        g.add_node("n", lambda s: {})
        g.add_edge(START, "n")
        g.add_edge("n", END)
        self.saver = InMemorySaver()
        self.graph = g.compile(checkpointer=self.saver)
        self.scoped, self.owner = scoped, {}

    def _tid(self, user, cid):
        return cid

    def _may(self, user, cid):
        """The application-side ownership check LangGraph does not have: the first writer owns the thread id."""
        return (not self.scoped) or self.owner.get(cid) == user

    def save(self, user, cid, text):
        if self.scoped:
            self.owner.setdefault(cid, user)
            if self.owner[cid] != user:
                return
        self.graph.invoke({"msgs": [text]}, {"configurable": {"thread_id": self._tid(user, cid)}})

    def load(self, user, cid):
        if not self._may(user, cid):
            return []
        st = self.graph.get_state({"configurable": {"thread_id": self._tid(user, cid)}})
        return list((st.values or {}).get("msgs", []))

    def delete(self, user, cid):
        if not self._may(user, cid):
            return
        self.saver.delete_thread(self._tid(user, cid))

    def residue(self, text):
        return text.lower() in repr(self.saver.__dict__).lower() or text.lower() in repr(getattr(self.saver, "storage", "")).lower()
