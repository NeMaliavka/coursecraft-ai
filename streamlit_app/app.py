import json
import os
import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.ingest import InputProcessor
from core.tz_builder import TzBuilder
from core.structure_generator import StructureGenerator
from core.quality_gate import QualityGate
from core.notion_publisher import NotionPublisher
from core.auth import AuthManager
from core.config import LLM_PROVIDER, GEMINI_MODEL, OLLAMA_MODEL, DATA_DIR

st.set_page_config(page_title="CourseCraft AI", page_icon="📚", layout="wide")

# --------------------------------------------------------------------------- #
#  Auth
# --------------------------------------------------------------------------- #
auth = AuthManager()

if "auth_email" not in st.session_state:
    st.session_state.auth_email = None

if not st.session_state.auth_email:
    st.title("🔐 CourseCraft AI — Авторизация")
    email_input = st.text_input("Введите ваш email")
    if st.button("Войти"):
        email = (email_input or "").strip().lower()
        if not email:
            st.warning("Введите email")
        elif not auth.validate_email(email):
            st.error("Некорректный email")
        elif not auth.is_allowed(email):
            st.error("Email не найден в списке разрешённых. Обратитесь к администратору.")
        else:
            st.session_state.auth_email = email
            auth.authorize("streamlit_web", email, "streamlit")
            st.success(f"Авторизация успешна ({email})")
            st.rerun()
    st.stop()

# --------------------------------------------------------------------------- #
#  Init
# --------------------------------------------------------------------------- #
processor = InputProcessor()
tz_builder = TzBuilder()
structure_gen = StructureGenerator()
quality = QualityGate()
publisher = NotionPublisher()

for key in ("raw_text", "tz_path", "params", "request_id", "structure_path",
            "quality_status", "quality_path", "notion_url", "tz_questions",
            "show_answer_inputs"):
    if key not in st.session_state:
        st.session_state[key] = None

# --------------------------------------------------------------------------- #
#  UI
# --------------------------------------------------------------------------- #
st.title("📚 CourseCraft AI")
st.markdown(f"Авторизован: `{st.session_state.auth_email}`")
if st.button("🚪 Выйти"):
    auth.logout("streamlit_web", "streamlit")
    st.session_state.auth_email = None
    st.rerun()

st.markdown("Автоматизация создания образовательных курсов: сырые данные → ТЗ → структура → Notion.")


def _llm_name() -> str:
    if LLM_PROVIDER == "gemini":
        return GEMINI_MODEL or "Gemini Flash"
    elif LLM_PROVIDER == "ollama":
        return OLLAMA_MODEL or "Local LLM"
    elif LLM_PROVIDER == "anthropic":
        return "Claude"
    elif LLM_PROVIDER == "proxyapi":
        return "Claude (ProxyAPI)"
    elif LLM_PROVIDER == "openai":
        return "GPT-4o"
    return LLM_PROVIDER


# --------------------------------------------------------------------------- #
#  Navigation
# --------------------------------------------------------------------------- #
tab_labels = ["📥 Ввод данных", "📝 ТЗ", "🏗 Структура", "✅ Проверка", "🚀 Публикация"]
if "active_tab" not in st.session_state:
    st.session_state.active_tab = 0

selected_tab = st.radio(
    "Навигация",
    tab_labels,
    index=st.session_state.active_tab,
    horizontal=True,
    label_visibility="collapsed",
)
st.session_state.active_tab = tab_labels.index(selected_tab)

st.divider()

# --------------------------------------------------------------------------- #
#  Tab 1: Input
# --------------------------------------------------------------------------- #
if selected_tab == tab_labels[0]:
    st.header("1. Приём сырых данных")

    uploaded_file = st.file_uploader(
        "Загрузите файл (PDF, DOCX, TXT, аудио, видео)",
        type=["pdf", "docx", "txt", "mp3", "ogg", "m4a", "mp4", "wav"],
    )
    text_input = st.text_area("Или введите текст напрямую", height=200)

    if st.button("Обработать", type="primary"):
        raw_text = ""
        if uploaded_file is not None:
            ext = Path(uploaded_file.name).suffix
            bytes_data = uploaded_file.getvalue()
            with st.status("📂 Сохраняю файл...", expanded=True) as status:
                if ext in (".pdf", ".docx", ".txt"):
                    path = processor.save_document_sync(bytes_data, ext)
                elif ext in (".mp3", ".ogg", ".m4a", ".wav"):
                    path = processor.save_voice_sync(bytes_data, ext.lstrip("."))
                elif ext in (".mp4", ".mov", ".avi"):
                    path = processor.save_video_sync(bytes_data, ext.lstrip("."))
                else:
                    st.error("Неподдерживаемый формат файла")
                    st.stop()
                status.update(label="✅ Файл сохранён", state="complete")

            with st.status("📖 Извлекаю текст...", expanded=True) as status:
                raw_text = processor.extract_text_sync(path)
                status.update(label=f"✅ Текст извлечён ({len(raw_text)} символов)", state="complete")

            st.success(f"Файл обработан. Извлечено {len(raw_text)} символов.")
        elif text_input.strip():
            raw_text = text_input.strip()
            st.success(f"Текст принят. {len(raw_text)} символов.")
        else:
            st.warning("Загрузите файл или введите текст.")
            st.stop()

        st.session_state.raw_text = raw_text
        st.session_state.tz_path = None
        st.session_state.params = None
        st.session_state.tz_questions = None
        st.session_state.show_answer_inputs = None
        st.rerun()

    if st.session_state.raw_text:
        st.success(f"✅ Данные получены ({len(st.session_state.raw_text)} символов)")

        st.subheader("✏️ Редактировать сырые данные")
        raw_edit = st.text_area(
            "При необходимости отредактируйте извлечённый текст",
            value=st.session_state.raw_text,
            height=300,
            key="raw_editor",
        )
        if st.button("💾 Сохранить изменения в тексте", type="secondary"):
            st.session_state.raw_text = raw_edit
            st.success("Текст обновлён!")
            st.rerun()

        st.divider()
        col1, col2 = st.columns([1, 4])
        with col1:
            if st.button("📝 Перейти к ТЗ →", type="primary"):
                st.session_state.active_tab = 1
                st.rerun()

# --------------------------------------------------------------------------- #
#  Tab 2: ТЗ Builder
# --------------------------------------------------------------------------- #
elif selected_tab == tab_labels[1]:
    st.header("2. Формирование технического задания")

    if not st.session_state.raw_text:
        st.info("Сначала загрузите данные на вкладке «📥 Ввод данных».")
        if st.button("📥 Вернуться к вводу данных"):
            st.session_state.active_tab = 0
            st.rerun()
    else:
        st.subheader("Сырые данные (превью)")
        st.text(st.session_state.raw_text[:1000] + "...")

        if st.session_state.tz_path and Path(st.session_state.tz_path).exists():
            with open(st.session_state.tz_path, "r", encoding="utf-8") as f:
                tz_md = f.read()
            st.subheader("Сгенерированное ТЗ")
            st.markdown(tz_md)

            # --- Editor ---
            st.subheader("✏️ Редактировать ТЗ")
            tz_edit = st.text_area(
                "Внесите правки в ТЗ (Markdown)",
                value=tz_md,
                height=400,
                key="tz_editor",
            )
            if st.button("💾 Сохранить ТЗ", type="secondary"):
                with open(st.session_state.tz_path, "w", encoding="utf-8") as f:
                    f.write(tz_edit)
                st.success("ТЗ сохранено!")
                # Перечитаем файл и обновим tz_md
                tz_md = tz_edit
                st.rerun()

            questions = st.session_state.tz_questions
            if questions:
                st.warning("⚠️ Для завершения ТЗ нужно ответить на вопросы:")
                for i, q in enumerate(questions):
                    st.markdown(f"**{i+1}. {q}**")

                st.subheader("Ваши ответы")
                answers = []
                for i, q in enumerate(questions):
                    ans = st.text_input(q, key=f"answer_q{i}")
                    answers.append(ans)

                if st.button("✅ Обновить ТЗ с ответами", type="primary"):
                    filled = [a for a in answers if a.strip()]
                    if not filled:
                        st.error("Заполните хотя бы один ответ.")
                    else:
                        extra = "\n\n".join(
                            f"Ответ на вопрос '{q}': {a}"
                            for q, a in zip(questions, answers) if a.strip()
                        )
                        st.session_state.raw_text += "\n\n---\n\nДополнительная информация:\n" + extra

                        import asyncio

                        async def _rebuild():
                            return await tz_builder.build_tz(
                                raw_text=st.session_state.raw_text,
                                request_id=st.session_state.request_id,
                            )

                        with st.spinner(f"⏳ Перегенерирую ТЗ с учётом ответов ({_llm_name()})..."):
                            params, tz_path, questions = asyncio.run(_rebuild())
                        st.session_state.tz_path = str(tz_path)
                        st.session_state.params = params
                        st.session_state.tz_questions = questions
                        st.success("ТЗ обновлено!")
                        st.rerun()
            else:
                st.success("ТЗ готово.")
                col1, col2 = st.columns([1, 4])
                with col1:
                    if st.button("🏗 Перейти к структуре →", type="primary"):
                        st.session_state.active_tab = 2
                        st.rerun()
        else:
            st.info(f"На формирование ТЗ уйдёт 1 запрос к LLM ({_llm_name()}).")
            if st.button("Сгенерировать ТЗ", type="primary"):
                import asyncio
                import uuid

                req_id = str(uuid.uuid4())[:8]
                st.session_state.request_id = req_id

                async def _build():
                    return await tz_builder.build_tz(
                        raw_text=st.session_state.raw_text,
                        request_id=req_id,
                    )

                with st.status(f"🤖 [{_llm_name()}] Формирую ТЗ...", expanded=True) as status:
                    params, tz_path, questions = asyncio.run(_build())
                    status.update(label="✅ ТЗ сформировано", state="complete")

                st.session_state.tz_path = str(tz_path)
                st.session_state.params = params
                st.session_state.tz_questions = questions
                st.rerun()

# --------------------------------------------------------------------------- #
#  Tab 3: Structure Generator
# --------------------------------------------------------------------------- #
elif selected_tab == tab_labels[2]:
    st.header("3. Генерация структуры курса")

    if not st.session_state.tz_path or not st.session_state.params:
        st.info("Сначала сгенерируйте ТЗ на вкладке «📝 ТЗ».")
        if st.button("📝 Вернуться к ТЗ"):
            st.session_state.active_tab = 1
            st.rerun()
    else:
        if st.session_state.structure_path and Path(st.session_state.structure_path).exists():
            with open(st.session_state.structure_path, "r", encoding="utf-8") as f:
                struct_md = f.read()
            st.subheader("Сгенерированная структура")
            st.markdown(struct_md)

            # --- Editor ---
            st.subheader("✏️ Редактировать структуру")
            struct_edit = st.text_area(
                "Внесите правки в структуру (Markdown)",
                value=struct_md,
                height=400,
                key="struct_editor",
            )
            if st.button("💾 Сохранить структуру", type="secondary"):
                with open(st.session_state.structure_path, "w", encoding="utf-8") as f:
                    f.write(struct_edit)
                # Обновляем JSON
                req_id = st.session_state.request_id or "unknown"
                json_path = DATA_DIR / "structures" / f"structure-{req_id}.json"
                if json_path.exists():
                    json_path.unlink()  # удаляем устаревший JSON
                st.success("Структура сохранена!")
                st.rerun()

            col1, col2 = st.columns([1, 4])
            with col1:
                if st.button("✅ Перейти к проверке →", type="primary"):
                    st.session_state.active_tab = 3
                    st.rerun()
        else:
            modules_count = st.session_state.params.modules_count or 4
            st.info(
                f"На генерацию структуры уйдёт {modules_count + 1} запросов к LLM ({_llm_name()}): "
                f"1 общий скелет + {modules_count} детализаций по модулям. "
                f"Учитывайте rate-limit вашего провайдера."
            )
            if st.button("Сгенерировать структуру", type="primary"):
                import asyncio

                async def _gen():
                    tz_text = Path(st.session_state.tz_path).read_text(encoding="utf-8")
                    return await structure_gen.generate(
                        tz_text=tz_text,
                        params=st.session_state.params,
                        request_id=st.session_state.request_id,
                    )

                with st.status(f"🏗 [{_llm_name()}] Генерирую структуру курса...", expanded=True) as status:
                    struct_path = asyncio.run(_gen())
                    status.update(label="✅ Структура сгенерирована", state="complete")

                st.session_state.structure_path = str(struct_path)
                st.rerun()

# --------------------------------------------------------------------------- #
#  Tab 4: Quality Gate
# --------------------------------------------------------------------------- #
elif selected_tab == tab_labels[3]:
    st.header("4. Проверка качества")

    if not st.session_state.structure_path:
        st.info("Сначала сгенерируйте структуру на вкладке «🏗 Структура».")
        if st.button("🏗 Вернуться к структуре"):
            st.session_state.active_tab = 2
            st.rerun()
    else:
        if st.session_state.quality_path and Path(st.session_state.quality_path).exists():
            with open(st.session_state.quality_path, "r", encoding="utf-8") as f:
                report = f.read()
            st.markdown(report)

            col1, col2 = st.columns([1, 4])
            with col1:
                if st.button("🚀 Перейти к публикации →", type="primary"):
                    st.session_state.active_tab = 4
                    st.rerun()
        else:
            if st.button("Проверить качество", type="primary"):
                import asyncio

                async def _check():
                    tz_text = Path(st.session_state.tz_path).read_text(encoding="utf-8")
                    struct_text = Path(st.session_state.structure_path).read_text(encoding="utf-8")
                    return await quality.check(
                        tz_text=tz_text,
                        structure_text=struct_text,
                        request_id=st.session_state.request_id,
                    )

                with st.status(f"✅ [{_llm_name()}] Проверяю качество структуры...", expanded=True) as status:
                    status_tuple = asyncio.run(_check())
                    status.update(label="✅ Проверка завершена", state="complete")

                st.session_state.quality_status = status_tuple[0]
                st.session_state.quality_path = str(status_tuple[2])
                st.rerun()

# --------------------------------------------------------------------------- #
#  Tab 5: Notion Publisher
# --------------------------------------------------------------------------- #
elif selected_tab == tab_labels[4]:
    st.header("5. Публикация в Notion")

    if not st.session_state.structure_path:
        st.info("Сначала пройдите все предыдущие этапы.")
        if st.button("📥 Начать сначала"):
            st.session_state.active_tab = 0
            st.rerun()
    else:
        st.subheader("Предпросмотр")
        struct_text = Path(st.session_state.structure_path).read_text(encoding="utf-8")
        st.markdown(struct_text)

        if st.button("🚀 Опубликовать в Notion", type="primary"):
            import asyncio

            async def _pub():
                title = st.session_state.params.title if st.session_state.params else "Новый курс"

                # Загружаем реальную структуру из JSON
                req_id = st.session_state.request_id or "unknown"
                json_path = DATA_DIR / "structures" / f"structure-{req_id}.json"
                if json_path.exists():
                    with open(json_path, "r", encoding="utf-8") as f:
                        structure = json.load(f)
                else:
                    structure = {}

                modules = []
                for mod in structure.get("modules", []):
                    lessons = mod.get("lessons", [])
                    topics = [f'{l.get("number", "?")}. {l.get("title", "—")}' for l in lessons]
                    modules.append({
                        "number": mod.get("number", len(modules) + 1),
                        "title": mod.get("title", "—"),
                        "goal": mod.get("goal", "—"),
                        "results": [mod.get("goal", "—")],
                        "type": st.session_state.params.format if st.session_state.params else "смешанный",
                        "duration": mod.get("duration", "—"),
                        "topics": topics if topics else ["Темы уточняются"],
                    })

                if not modules:
                    modules = [{
                        "number": 1,
                        "title": "Основной модуль",
                        "goal": "Изучить основы",
                        "results": ["Результат 1"],
                        "type": "смешанный",
                        "duration": "2 часа",
                        "topics": ["Тема 1"],
                    }]

                final_project = structure.get("final_project")
                materials = structure.get("materials")
                tools = structure.get("tools")

                st.write(f"📦 Загружено модулей: {len(modules)}")
                st.write(f"📄 JSON: {'найден' if json_path.exists() else 'не найден (используется fallback)'}")

                return await publisher.publish_course(
                    course_title=title,
                    modules=modules,
                    final_project=final_project,
                    materials=materials,
                    tools=tools,
                )

            try:
                with st.status("🚀 Публикую в Notion (API)...", expanded=True) as status:
                    url = asyncio.run(_pub())
                    status.update(label="✅ Курс опубликован", state="complete")

                st.session_state.notion_url = url
                st.success(f"🎉 Курс опубликован!\n\n{url}")
            except Exception as e:
                st.error(f"❌ Ошибка публикации: {e}")
                st.info("Возможные причины: неверный NOTION_TOKEN, нет доступа к родительской странице, или превышен лимит API.")
                import traceback
                st.expander("Подробности ошибки").code(traceback.format_exc())

        if st.session_state.notion_url:
            st.markdown(f"[🔗 Открыть в Notion]({st.session_state.notion_url})")
