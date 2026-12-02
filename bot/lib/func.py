"""Outgoing message helpers."""

import inspect

from neonize.proto.waE2E.WAWebProtobufsE2E_pb2 import ContextInfo


class MyFunc:
    def __init__(self, client):
        self.client = client
        # key: Chat.User (str) -> ready-to-use ContextInfo
        self._expiration_context: dict[str, ContextInfo] = {}
        self._patch_send_message()

    def _patch_send_message(self):
        original = self.client.send_message
        if "context_info" not in inspect.signature(original).parameters:
            return

        expiration_context = self._expiration_context

        async def patched_send(*args, **kwargs):
            jid = args[0] if args else kwargs.get("to")
            user = getattr(jid, "User", None)
            if user is not None:
                context = expiration_context.get(user)
                if context is not None:
                    existing = kwargs.get("context_info")
                    if existing is None:
                        kwargs["context_info"] = context
                    else:
                        merged = ContextInfo()
                        merged.CopyFrom(existing)
                        merged.MergeFrom(context)
                        kwargs["context_info"] = merged
            return await original(*args, **kwargs)

        self.client.send_message = patched_send

    def set_expiration(self, chat_user: str, expiration: int):
        if expiration > 0:
            current = self._expiration_context.get(chat_user)
            if current is None or current.expiration != expiration:
                self._expiration_context[chat_user] = ContextInfo(
                    expiration=expiration
                )
        else:
            self._expiration_context.pop(chat_user, None)

    def get_expiration(self, chat_user: str) -> int:
        context = self._expiration_context.get(chat_user)
        return context.expiration if context is not None else 0