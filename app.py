from pathlib import Path

import streamlit as st

from src.agent import apply_to_job, can_apply
from src.ai_generator import generate_ai_content, letter_to_docx
from src.cv_parser import parse_cv
from src.database import (
    VALID_STATUSES,
    count_applications,
    create_user,
    delete_user,
    get_activity_log,
    get_all_jobs,
    get_applications,
    get_profile,
    get_user,
    has_obtained_interview,
    init_db,
    reset_agent,
    save_jobs,
    save_profile,
    update_application_status,
    update_user_plan,
    verify_user,
)
from src.job_collector import collect_from_apis, load_demo_jobs
from src.matcher import rank_jobs
from src.plans import PLANS, PLAN_ORDER, get_plan

st.set_page_config(page_title="Entretien Garanti", page_icon="💼", layout="wide")


@st.cache_resource
def _ensure_db():
    init_db()
    return True


_ensure_db()

STATUS_LABELS = {
    "a_envoyer": "À envoyer",
    "envoyee": "Envoyée",
    "reponse": "Réponse reçue",
    "entretien": "Entretien obtenu",
    "refus": "Refusée",
}

if "user_id" not in st.session_state:
    st.session_state.user_id = None
if "generated" not in st.session_state:
    st.session_state.generated = {}


def logout():
    st.session_state.user_id = None
    st.session_state.generated = {}
    st.rerun()


# ---------------------------------------------------------------------------
# Authentication screen
# ---------------------------------------------------------------------------

def login_screen():
    st.title("💼 Entretien Garanti")
    st.caption("Agent IA de candidature automatique — Mini-projet universitaire")

    mode = st.radio(
        "Mode",
        ["login", "register"],
        format_func=lambda m: "Se connecter" if m == "login" else "Créer un compte",
        horizontal=True,
        key="auth_mode",
    )

    if mode == "login":
        with st.form("login_form"):
            email = st.text_input("Email", key="login_email")
            password = st.text_input(
                "Mot de passe", type="password", key="login_pw"
            )
            if st.form_submit_button("Se connecter"):
                user = verify_user(email, password)
                if user:
                    st.session_state.user_id = user["id"]
                    st.rerun()
                else:
                    st.error("Email ou mot de passe incorrect.")
    else:
        with st.form("register_form"):
            name = st.text_input("Nom complet", key="reg_name")
            email = st.text_input("Email", key="reg_email")
            password = st.text_input(
                "Mot de passe (min 6 caractères)", type="password", key="reg_pw"
            )
            password2 = st.text_input(
                "Confirmer le mot de passe", type="password", key="reg_pw2"
            )
            consent = st.checkbox(
                "J'accepte que mes données (CV, profil, candidatures) soient "
                "stockées localement dans SQLite. Je peux supprimer mon compte "
                "à tout moment depuis l'onglet Profil.",
                key="reg_consent",
            )
            if st.form_submit_button("Créer mon compte"):
                if not consent:
                    st.error("Vous devez accepter le stockage des données.")
                elif password != password2:
                    st.error("Les mots de passe ne correspondent pas.")
                else:
                    try:
                        uid = create_user(name, email, password, plan="free")
                        st.session_state.user_id = uid
                        st.rerun()
                    except ValueError as e:
                        st.error(str(e))
# ---------------------------------------------------------------------------
# Gate
# ---------------------------------------------------------------------------

if st.session_state.user_id is None:
    login_screen()
    st.stop()

user_id = st.session_state.user_id
user = get_user(user_id)
if not user:
    st.session_state.user_id = None
    st.error("Session invalide, veuillez vous reconnecter.")
    st.stop()

plan = get_plan(user["plan"])
n_apps = count_applications(user_id)
remaining = max(0, plan["max_applications"] - n_apps)
interview_obtained = has_obtained_interview(user_id)


# ---------------------------------------------------------------------------
# Header
# ---------------------------------------------------------------------------

c1, c2, c3, c4 = st.columns([3, 1, 1, 1])
c1.title("💼 Entretien Garanti")
c1.caption(
    f"Connecté : **{user['name']}** ({user['email']}) — "
    f"Plan **{plan['label']}**"
)
c2.metric("Candidatures", f"{n_apps}/{plan['max_applications']}")
c3.metric("Restantes", remaining)
if c4.button("Se déconnecter"):
    logout()

if interview_obtained:
    st.success(
        "🎉 Entretien obtenu ! Règle d'arrêt activée — aucune nouvelle "
        "candidature possible."
    )
    if st.button("Réinitialiser la règle d'arrêt (démonstration)"):
        reset_agent(user_id)
        st.rerun()


t1, t2, t3, t4, t5, t6 = st.tabs([
    "👤 Profil & CV",
    "🔍 Collecte",
    "🎯 Matching & Lettres",
    "📋 Candidatures",
    "💳 Abonnement",
    "📜 Journal",
])


# ---------------------------------------------------------------------------
# Tab 1 — Profile & CV
# ---------------------------------------------------------------------------

with t1:
    uploaded = st.file_uploader(
        "Importer votre CV (PDF ou DOCX)", type=["pdf", "docx"]
    )
    st.caption(
        "⚠️ Les PDF scannés sans couche texte ne sont pas pris en charge "
        "(pas d'OCR). Utilisez un PDF généré depuis un traitement de texte."
    )

    if uploaded and st.button("Analyser le CV"):
        tmp = Path("data") / f"tmp_{uploaded.name}"
        tmp.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_bytes(uploaded.read())
        parsed = parse_cv(tmp)
        tmp.unlink(missing_ok=True)
        # Preserve the user's saved preferences across a re-upload
        existing = get_profile(user_id) or {}
        parsed["target_title"] = existing.get("target_title", "")
        parsed["target_city"] = existing.get("target_city", "")
        save_profile(user_id, parsed)
        st.success("CV analysé et enregistré. Vérifiez les champs ci-dessous.")
        st.rerun()

    profile = get_profile(user_id)
    if profile:
        st.subheader("Profil extrait (à vérifier / corriger)")
        a, b = st.columns(2)
        full_name = a.text_input("Nom", profile.get("full_name", ""))
        email = b.text_input("Email", profile.get("email", ""))
        c, d = st.columns(2)
        phone = c.text_input("Téléphone", profile.get("phone", ""))
        city = d.text_input("Ville", profile.get("city", ""))
        skills_txt = st.text_input(
            "Compétences (séparées par virgule)",
            ", ".join(profile.get("skills", [])),
        )
        target_title = st.text_input(
            "Poste recherché", profile.get("target_title", "")
        )
        target_city = st.text_input(
            "Ville cible",
            profile.get("target_city") or profile.get("city") or "",
        )

        if profile.get("experiences"):
            st.write("**Expériences extraites :**")
            for e in profile["experiences"][:10]:
                if "company" in e or "position" in e:
                    line = e.get("company", "")
                    if e.get("position"):
                        if line:
                            line = f"**{line}** — {e['position']}"
                        else:
                            line = f"**{e['position']}**"
                    if e.get("dates"):
                        line += f" ({e['dates']})"
                    st.write(line)
                    for b in e.get("description", []):
                        st.write(f"  - {b}")
                else:
                    st.write(f"- {e.get('raw', '')}")

        if profile.get("education"):
            st.write("**Formation extraite :**")
            for e in profile["education"][:10]:
                if "degree" in e or "institution" in e:
                    line = e.get("degree", "")
                    if e.get("institution"):
                        line += f" — {e['institution']}"
                    if e.get("dates"):
                        line += f" ({e['dates']})"
                    st.write(f"- {line}")
                else:
                    st.write(f"- {e.get('raw', '')}")
        if profile.get("languages"):
            st.write(
                f"**Langues détectées :** {', '.join(profile['languages'])}"
            )

        if st.button("💾 Enregistrer les modifications"):
            profile.update({
                "full_name": full_name,
                "email": email,
                "phone": phone,
                "city": city,
                "target_title": target_title,
                "target_city": target_city,
                "skills": [
                    s.strip().lower()
                    for s in skills_txt.split(",")
                    if s.strip()
                ],
            })
            save_profile(user_id, profile)
            st.success("Profil mis à jour !")

        st.divider()
        st.subheader("🗑️ Supprimer mon compte")
        st.warning(
            "Cette action supprime définitivement votre profil, vos "
            "candidatures et votre journal. Les offres partagées ne sont "
            "pas affectées."
        )
        if st.checkbox("Je confirme vouloir supprimer mon compte"):
            if st.button("Supprimer définitivement"):
                delete_user(user_id)
                logout()


# ---------------------------------------------------------------------------
# Tab 2 — Job collection
# ---------------------------------------------------------------------------

with t2:
    st.caption(
        "Sources : APIs publiques (Arbeitnow, Remotive) + jeu de démonstration "
        "hors-ligne. Les offres de démo sont identifiées par source='demo'."
    )
    c1, c2 = st.columns(2)
    kw = c1.text_input("Mot-clé", "data")
    c2.text_input("Ville / Pays", "Morocco")

    b1, b2 = st.columns(2)
    if b1.button("🌐 APIs publiques (Arbeitnow + Remotive)"):
        try:
            jobs = collect_from_apis(kw)
            added = save_jobs(jobs)
            st.success(
                f"{added} nouvelles offres ajoutées ({len(jobs)} collectées)."
            )
        except Exception as e:
            st.error(f"Erreur de collecte : {e}")
    if b2.button("📦 Jeu de démonstration hors-ligne"):
        jobs = load_demo_jobs()
        if not jobs:
            st.warning(
                "Le fichier data/demo_jobs.json est absent. "
                "Ajoutez-le au dépôt."
            )
        else:
            added = save_jobs(jobs)
            st.success(f"{added} offres de démo ajoutées.")

    st.info(f"Total en base : **{len(get_all_jobs())}** offres.")


# ---------------------------------------------------------------------------
# Tab 3 — Matching
# ---------------------------------------------------------------------------

with t3:
    profile = get_profile(user_id)
    if not profile:
        st.warning("Importez d'abord votre CV dans l'onglet Profil & CV.")
    else:
        ok, msg = can_apply(user_id)
        if not ok:
            st.warning(msg)
        if n_apps >= plan["max_applications"]:
            st.warning(
                f"Limite du plan **{plan['label']}** atteinte : "
                f"{n_apps}/{plan['max_applications']}. "
                "Changez de plan dans l'onglet Abonnement."
            )

        for j in rank_jobs(profile, get_all_jobs(), limit=20):
            header = (
                f"⭐ {int(j['score'] * 100)}% — "
                f"{j['title']} @ {j['company']} ({j['city']})"
            )
            with st.expander(header):
                st.write(f"**Explication :** {j['explanation']}")
                if j["url"]:
                    st.markdown(f"[Voir l'offre]({j['url']})")

                gen_key = f"gen_{j['id']}"
                if st.button(
                    "✍️ Générer lettre & prépa",
                    key=gen_key,
                    help=(
                        "Plan Free : template uniquement."
                        if not plan["llm_enabled"]
                        else None
                    ),
                ):
                    st.session_state.generated[j["id"]] = generate_ai_content(
                        profile, j, use_llm=plan["llm_enabled"]
                    )
                    # Drop any user edit so the text area shows the fresh letter
                    st.session_state.pop(f"txt_{j['id']}", None)

                gen = st.session_state.generated.get(j["id"])
                if gen:
                    if gen["mode"].startswith("template"):
                        st.info(
                            f"Mode : **{gen['mode']}** — lettre générée par "
                            "template (pas d'IA)."
                        )
                    else:
                        st.success(f"Mode : **{gen['mode']}**")

                    letter = st.text_area(
                        "Lettre (modifiable avant enregistrement)",
                        gen["cover_letter"],
                        height=220,
                        key=f"txt_{j['id']}",
                    )
                    st.download_button(
                        "📄 Télécharger .docx",
                        letter_to_docx(letter),
                        file_name=f"lettre_{j['id']}.docx",
                        key=f"dl_{j['id']}",
                    )

                    if gen["questions"]:
                        if plan["interview_prep"]:
                            st.write("**Questions probables d'entretien :**")
                            for q in gen["questions"]:
                                st.write(f"- {q}")
                        else:
                            st.caption(
                                "💡 Préparation d'entretien disponible sur "
                                "le plan Premium."
                            )

                    ca, cb = st.columns(2)
                    if ca.button(
                        "💾 Enregistrer (À envoyer)", key=f"save_{j['id']}"
                    ):
                        try:
                            apply_to_job(
                                user_id, j, j["score"], letter,
                                status="a_envoyer",
                            )
                            st.success("Candidature enregistrée !")
                            st.rerun()
                        except ValueError as e:
                            st.error(str(e))
                    if cb.button(
                        "🚀 Marquer envoyée", key=f"sent_{j['id']}"
                    ):
                        try:
                            apply_to_job(
                                user_id, j, j["score"], letter,
                                status="envoyee",
                            )
                            st.success("Candidature marquée envoyée !")
                            st.rerun()
                        except ValueError as e:
                            st.error(str(e))


# ---------------------------------------------------------------------------
# Tab 4 — Applications
# ---------------------------------------------------------------------------

with t4:
    apps = get_applications(user_id)
    if not apps:
        st.info("Aucune candidature pour le moment.")
    for a in apps:
        label = STATUS_LABELS.get(a["status"], a["status"])
        title = (
            f"[{label}] {a['title']} @ {a['company']} "
            f"(score {int(a['score'] * 100)}%)"
        )
        with st.expander(title):
            st.text(a["cover_letter"])
            new_st = st.selectbox(
                "Statut",
                VALID_STATUSES,
                index=VALID_STATUSES.index(a["status"]),
                format_func=lambda s: STATUS_LABELS.get(s, s),
                key=f"st_{a['id']}",
            )
            if st.button("Mettre à jour", key=f"upd_{a['id']}"):
                try:
                    update_application_status(user_id, a["id"], new_st)
                    st.rerun()
                except ValueError as e:
                    st.error(str(e))


# ---------------------------------------------------------------------------
# Tab 5 — Subscription
# ---------------------------------------------------------------------------

with t5:
    st.subheader(f"Plan actuel : **{plan['label']}**")
    st.info(
        "⚠️ Changement de plan **simulé** — aucun paiement réel n'est "
        "effectué. Cette fonctionnalité existe uniquement pour la "
        "démonstration."
    )
    st.write(f"Candidatures utilisées : **{n_apps}/{plan['max_applications']}**")
    st.write(
        f"Lettres IA : **{'Oui (Groq + template)' if plan['llm_enabled'] else 'Template uniquement'}**"
    )
    st.write(
        f"Préparation entretien : **{'Oui' if plan['interview_prep'] else 'Non'}**"
    )

    st.subheader("Changer de plan (simulation)")
    choice = st.selectbox(
        "Choisir un plan",
        PLAN_ORDER,
        index=PLAN_ORDER.index(user["plan"]),
        format_func=lambda k: (
            f"{PLANS[k]['label']} — max {PLANS[k]['max_applications']} candidatures"
        ),
    )
    if st.button("Appliquer (simulation)"):
        update_user_plan(user_id, choice)
        st.success(f"Plan → {PLANS[choice]['label']} (simulation).")
        st.rerun()

    st.subheader("Comparaison des plans")
    rows = []
    for k in PLAN_ORDER:
        p = PLANS[k]
        rows.append({
            "Plan": p["label"],
            "Candidatures max": p["max_applications"],
            "Lettres IA": "Oui" if p["llm_enabled"] else "Template",
            "Prépa entretien": "Oui" if p["interview_prep"] else "Non",
        })
    st.table(rows)


# ---------------------------------------------------------------------------
# Tab 6 — Activity log
# ---------------------------------------------------------------------------

with t6:
    logs = get_activity_log(user_id, limit=100)
    if not logs:
        st.info("Aucune activité pour le moment.")
    for row in logs:
        st.write(
            f"`{row['created_at']}` — **{row['action']}** : {row['details']}"
        )