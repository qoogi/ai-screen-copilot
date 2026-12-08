"""Google Gemini API streaming worker for screenshot Q&A and follow-ups."""

from __future__ import annotations

from PyQt6.QtCore import QThread, pyqtSignal
from google import genai
from google.genai import types


class GeminiWorker(QThread):
    """Runs Gemini API requests off the main Qt thread with real-time streaming."""

    chunk_received = pyqtSignal(str)
    finished_response = pyqtSignal(str)
    error_occurred = pyqtSignal(str)

    def __init__(
        self,
        api_key: str,
        model: str,
        system_prompt: str,
        image_bytes: bytes | None = None,
        user_prompt: str = "",
        previous_answer: str = "",
        chat_history: list[tuple[str, str]] | None = None,
        ui_lang: str = "en",
        reply_lang: str = "auto",
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._api_key = api_key
        self._model = model
        self._system_prompt = system_prompt
        self._image_bytes = image_bytes
        self._user_prompt = user_prompt
        self._previous_answer = previous_answer
        self._chat_history = list(chat_history or [])
        self._ui_lang = ui_lang or "en"
        self._reply_lang = reply_lang or "auto"

    def run(self) -> None:
        if not self._api_key.strip():
            self.error_occurred.emit(
                "Gemini API key is not configured. Click the gear icon (Settings) to add your API key."
            )
            return

        try:
            client = genai.Client(api_key=self._api_key.strip())

            contents: list = []

            # Include recent text turns from this tab so objection-handling stays coherent
            if self._chat_history:
                hist_lines = ["Conversation history in this support chat tab:"]
                for idx, (u_msg, a_msg) in enumerate(self._chat_history[-6:], 1):
                    hist_lines.append(f"--- Turn {idx} ---")
                    if u_msg:
                        hist_lines.append(f"User / Agent note: {u_msg}")
                    if a_msg:
                        hist_lines.append(f"Assistant reply: {a_msg}")
                contents.append("\n".join(hist_lines))

            if self._image_bytes:
                contents.append(
                    types.Part.from_bytes(data=self._image_bytes, mime_type="image/png")
                )

            checklist_lang = "Ukrainian" if self._ui_lang == "uk" else "English"
            lang_instruction = (
                f"Write the Action Checklist in {checklist_lang}. "
                + (
                    "Write Option 1 and Option 2 customer replies in natural, polite Support Ukrainian."
                    if self._reply_lang == "uk"
                    else "Write Option 1 and Option 2 customer replies in natural, polite Support English."
                    if self._reply_lang == "en"
                    else "Write Option 1 and Option 2 customer replies in the SAME language as the customer's message."
                )
            )

            if self._user_prompt.strip():
                if self._chat_history:
                    prompt_text = (
                        f"New message / agent update in this same chat:\n{self._user_prompt.strip()}\n\n"
                        "This is a continuation of an ongoing live chat: DO NOT start with 'Hello!' or greet again. "
                        f"Continue handling this customer seamlessly without repeating verbatim what was already explained. {lang_instruction}"
                    )
                elif self._previous_answer.strip() and not self._image_bytes:
                    prompt_text = (
                        f"Previous answer context:\n{self._previous_answer}\n\n"
                        f"Follow-up request: {self._user_prompt.strip()}\n{lang_instruction}"
                    )
                else:
                    prompt_text = f"{self._user_prompt.strip()}\n\n{lang_instruction}"
            else:
                if self._chat_history:
                    prompt_text = (
                        "Read the new customer message / objection shown in this screenshot. "
                        "This is a continuation of an ongoing live chat: DO NOT start with 'Hello!' or greet again. "
                        f"Hold firm on verified knowledge-base rules and answer every point concisely. {lang_instruction}"
                    )
                else:
                    prompt_text = (
                        "Read the customer message or question visible on this screenshot "
                        f"and provide the L1 Support action checklist and 2 ready-to-send replies. {lang_instruction}"
                    )

            contents.append(prompt_text)

            config = types.GenerateContentConfig(
                system_instruction=self._system_prompt,
                temperature=0.3,
            )

            full_text_parts: list[str] = []
            stream = client.models.generate_content_stream(
                model=self._model,
                contents=contents,
                config=config,
            )

            for chunk in stream:
                if self.isInterruptionRequested():
                    return
                text = getattr(chunk, "text", None)
                if text:
                    full_text_parts.append(text)
                    self.chunk_received.emit("".join(full_text_parts))

            final_text = "".join(full_text_parts).strip()
            if not final_text:
                final_text = "No response was generated. Try capturing a clearer region."
            self.finished_response.emit(final_text)

        except Exception as exc:
            msg = str(exc)
            if "API_KEY_INVALID" in msg or "401" in msg:
                msg = "Invalid Gemini API key. Please check your key in Settings."
            elif "429" in msg or "RESOURCE_EXHAUSTED" in msg:
                msg = "Rate limit reached on Gemini API. Wait a few seconds and try again."
            self.error_occurred.emit(msg)
