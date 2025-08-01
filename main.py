"""
main.py
-------

Point d'entrée de l'application web Ride With Me. Cette application s'appuie
sur FastAPI pour gérer les requêtes HTTP et sur Starlette pour la gestion
des sessions et du rendu de modèles HTML via Jinja2. Les données sont
persistées dans une base SQLite via le module `database.py`.

L'application offre une interface utilisateur simple :

- inscription et authentification
- consultation des entraînements et inscription/désinscription
- création d'entraînements
- pages de profil avec possibilité de suivre/dé-suivre d'autres membres
- recherche d'entraînements par ville
- import manuel d'activités

Pour lancer le serveur :

```
uvicorn main:app --reload --port 8000
```
"""

from datetime import datetime
from fastapi import FastAPI, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.templating import Jinja2Templates
from typing import Optional

import hmac
import hashlib

from . import database as db


app = FastAPI()

# Initialisation de la base de données au démarrage
db.init_db()

import os

# Détermination des chemins absolus pour les modèles et les fichiers statiques
BASE_DIR = os.path.dirname(__file__)
templates = Jinja2Templates(directory=os.path.join(BASE_DIR, "templates"))

# Montre les fichiers statiques (CSS)
app.mount(
    "/static",
    StaticFiles(directory=os.path.join(BASE_DIR, "static")),
    name="static",
)

# Clé secrète pour signer le cookie de session. À changer en production.
SECRET_KEY = "change-me-to-a-random-secret-key"

from urllib.parse import parse_qs


async def parse_form_data(request: Request) -> dict:
    """Parse un corps de requête application/x-www-form-urlencoded sans dépendances externes.

    Starlette requiert `python-multipart` pour `request.form()`. Pour éviter cette
    dépendance, nous analysons manuellement le corps de la requête. Cette
    fonction retourne un dictionnaire {clef: valeur} où chaque valeur est la
    première entrée correspondante.
    """
    body = await request.body()
    # Le corps est encodé en UTF-8
    text = body.decode('utf-8') if body else ''
    data = parse_qs(text, keep_blank_values=True)
    return {k: v[0] if isinstance(v, list) and v else '' for k, v in data.items()}


def create_session_cookie(user_id: int) -> str:
    """Crée une valeur de cookie session sous la forme 'id|signature'."""
    msg = str(user_id).encode('utf-8')
    signature = hmac.new(SECRET_KEY.encode('utf-8'), msg, hashlib.sha256).hexdigest()
    return f"{user_id}|{signature}"


def parse_session_cookie(cookie_value: str) -> Optional[int]:
    """Vérifie la signature du cookie et renvoie l'id utilisateur s'il est valide."""
    try:
        user_id_str, signature = cookie_value.split('|', 1)
        msg = user_id_str.encode('utf-8')
        expected_signature = hmac.new(SECRET_KEY.encode('utf-8'), msg, hashlib.sha256).hexdigest()
        if hmac.compare_digest(signature, expected_signature):
            return int(user_id_str)
    except Exception:
        return None
    return None


def get_logged_in_user(request: Request) -> Optional[dict]:
    """Récupère l'utilisateur connecté à partir du cookie de session."""
    session_cookie = request.cookies.get('session')
    if session_cookie:
        user_id = parse_session_cookie(session_cookie)
        if user_id:
            return db.get_user_by_id(user_id)
    return None


@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    trainings = db.list_trainings()
    current_user = get_logged_in_user(request)
    return templates.TemplateResponse(
        "index.html",
        {"request": request, "trainings": trainings, "current_user": current_user},
    )


@app.get("/register", response_class=HTMLResponse)
async def register_get(request: Request):
    current_user = get_logged_in_user(request)
    return templates.TemplateResponse(
        "register.html", {"request": request, "error": None, "current_user": current_user}
    )


@app.post("/register", response_class=HTMLResponse)
async def register_post(request: Request):
    form = await parse_form_data(request)
    username = form.get("username")
    email = form.get("email")
    password = form.get("password")
    city = form.get("city") or None
    bio = form.get("bio") or None
    # Validation simple
    if db.get_user_by_username(username):
        error = "Ce nom d'utilisateur est déjà pris."
        return templates.TemplateResponse(
            "register.html", {"request": request, "error": error, "current_user": None}
        )
    user_id = db.create_user(username, email, password, city, bio)
    if not user_id:
        error = "Impossible de créer l'utilisateur (adresse email peut-être déjà utilisée)."
        return templates.TemplateResponse(
            "register.html", {"request": request, "error": error, "current_user": None}
        )
    # Auto-login : retourner une réponse de redirection et définir le cookie
    response = RedirectResponse(url="/", status_code=status.HTTP_302_FOUND)
    cookie_val = create_session_cookie(user_id)
    response.set_cookie("session", cookie_val, httponly=True, max_age=60 * 60 * 24 * 7)
    return response


@app.get("/login", response_class=HTMLResponse)
async def login_get(request: Request):
    current_user = get_logged_in_user(request)
    return templates.TemplateResponse("login.html", {"request": request, "error": None, "current_user": current_user})


@app.post("/login", response_class=HTMLResponse)
async def login_post(request: Request):
    form = await parse_form_data(request)
    username = form.get("username")
    password = form.get("password")
    user = db.authenticate_user(username, password)
    if not user:
        error = "Nom d'utilisateur ou mot de passe incorrect."
        return templates.TemplateResponse(
            "login.html", {"request": request, "error": error, "current_user": None}
        )
    # Définir le cookie de session et rediriger
    response = RedirectResponse(url="/", status_code=status.HTTP_302_FOUND)
    cookie_val = create_session_cookie(user["id"])
    response.set_cookie("session", cookie_val, httponly=True, max_age=60 * 60 * 24 * 7)
    return response


@app.get("/logout")
async def logout(request: Request):
    response = RedirectResponse(url="/", status_code=status.HTTP_302_FOUND)
    response.delete_cookie("session")
    return response


@app.get("/trainings/propose", response_class=HTMLResponse)
async def propose_training_get(request: Request):
    user = get_logged_in_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    return templates.TemplateResponse(
        "propose_training.html", {"request": request, "error": None, "current_user": user}
    )


@app.post("/trainings/propose", response_class=HTMLResponse)
async def propose_training_post(request: Request):
    user = get_logged_in_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    form = await parse_form_data(request)
    title = form.get("title") or None
    location = form.get("location")
    date = form.get("date")
    time_str = form.get("time")
    distance = form.get("distance")
    difficulty = form.get("difficulty")
    max_participants = form.get("max_participants")
    route_link = form.get("route_link") or None
    description = form.get("description") or None
    # Convertir les valeurs numériques
    try:
        distance_val = float(distance)
        max_participants_val = int(max_participants)
    except (TypeError, ValueError):
        error = "La distance et le nombre de participants doivent être valides."
        return templates.TemplateResponse(
            "propose_training.html", {"request": request, "error": error, "current_user": user}
        )
    # Vérifier la date et l'heure
    try:
        datetime.strptime(date, "%Y-%m-%d")
        datetime.strptime(time_str, "%H:%M")
    except Exception:
        error = "Date ou heure invalide."
        return templates.TemplateResponse(
            "propose_training.html", {"request": request, "error": error, "current_user": user}
        )
    if distance_val <= 0 or max_participants_val <= 0:
        error = "La distance et le nombre de participants doivent être positifs."
        return templates.TemplateResponse(
            "propose_training.html", {"request": request, "error": error, "current_user": user}
        )
    db.create_training(
        creator_id=user["id"],
        title=title,
        location=location,
        date=date,
        time=time_str,
        distance=distance_val,
        difficulty=difficulty,
        max_participants=max_participants_val,
        route_link=route_link,
        description=description,
    )
    return RedirectResponse(url="/", status_code=status.HTTP_302_FOUND)


@app.get("/training/{training_id}", response_class=HTMLResponse)
async def training_detail(request: Request, training_id: int):
    training = db.get_training(training_id)
    if not training:
        return HTMLResponse("<h1>Entraînement introuvable</h1>", status_code=404)
    creator = db.get_user_by_id(training["creator_id"])
    participants = db.get_training_participants(training_id)
    participant_count = len(participants)
    current_user = get_logged_in_user(request)
    joined = False
    if current_user:
        joined = any(p["id"] == current_user["id"] for p in participants)
    # Récupérer les commentaires
    comments = db.list_comments(training_id)
    return templates.TemplateResponse(
        "training_detail.html",
        {
            "request": request,
            "training": training,
            "creator": creator,
            "participants": participants,
            "participant_count": participant_count,
            "joined": joined,
            "current_user": current_user,
            "comments": comments,
        },
    )


@app.post("/training/{training_id}/join")
async def join_training(request: Request, training_id: int):
    user = get_logged_in_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    # Effectuer l'inscription
    success = db.join_training(training_id, user["id"])
    # Si succès, envoyer une notification au créateur de l'entraînement
    if success:
        training = db.get_training(training_id)
        if training and training["creator_id"] != user["id"]:
            creator_id = training["creator_id"]
            message = f"{user['username']} s'est inscrit à votre entraînement '{training.get('title') or training['location']}'"
            link = f"/training/{training_id}"
            db.create_notification(creator_id, message, link)
    return RedirectResponse(url=f"/training/{training_id}", status_code=status.HTTP_302_FOUND)


@app.post("/training/{training_id}/leave")
async def leave_training(request: Request, training_id: int):
    user = get_logged_in_user(request)
    if user:
        db.leave_training(training_id, user["id"])
    return RedirectResponse(url=f"/training/{training_id}", status_code=status.HTTP_302_FOUND)


@app.get("/search", response_class=HTMLResponse)
async def search_trainings(request: Request, city: Optional[str] = None):
    trainings = None
    if city:
        trainings = db.list_trainings(city=city)
    current_user = get_logged_in_user(request)
    return templates.TemplateResponse(
        "search.html",
        {"request": request, "city": city, "trainings": trainings, "current_user": current_user},
    )


@app.get("/profile/{username}", response_class=HTMLResponse)
async def profile(request: Request, username: str):
    user = db.get_user_by_username(username)
    if not user:
        return HTMLResponse("<h1>Utilisateur introuvable</h1>", status_code=404)
    current = get_logged_in_user(request)
    # Récupérer les entraînements proposés par l'utilisateur
    user_trainings = [tr for tr in db.list_trainings() if tr["creator_id"] == user["id"]]
    # Activités
    activities = db.get_user_activities(user["id"])
    # Followers et following
    followers = db.get_followers(user["id"])
    following = db.get_following(user["id"])
    # Déterminer si l'utilisateur courant suit la page consultée
    is_following_flag = False
    if current:
        is_following_flag = db.is_following(current["id"], user["id"])
    return templates.TemplateResponse(
        "profile.html",
        {
            "request": request,
            "user": user,
            "trainings": user_trainings,
            "activities": activities,
            "followers": followers,
            "following": following,
            "is_following": is_following_flag,
            "current_user": current,
        },
    )


@app.post("/follow/{username}")
async def follow(request: Request, username: str):
    current = get_logged_in_user(request)
    if not current:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    user = db.get_user_by_username(username)
    if user:
        db.follow_user(current["id"], user["id"])
        # Envoyer une notification à l'utilisateur suivi
        if user["id"] != current["id"]:
            message = f"{current['username']} a commencé à vous suivre"
            link = f"/profile/{current['username']}"
            db.create_notification(user["id"], message, link)
    return RedirectResponse(url=f"/profile/{username}", status_code=status.HTTP_302_FOUND)


@app.post("/unfollow/{username}")
async def unfollow(request: Request, username: str):
    current = get_logged_in_user(request)
    if not current:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    user = db.get_user_by_username(username)
    if user:
        db.unfollow_user(current["id"], user["id"])
    return RedirectResponse(url=f"/profile/{username}", status_code=status.HTTP_302_FOUND)


@app.get("/activities/import", response_class=HTMLResponse)
async def import_activity_get(request: Request):
    user = get_logged_in_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    return templates.TemplateResponse(
        "import_activity.html",
        {"request": request, "current_user": user},
    )


@app.post("/activities/import")
async def import_activity_post(request: Request):
    user = get_logged_in_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    form = await parse_form_data(request)
    source = form.get("source")
    external_id = form.get("external_id") or None
    name = form.get("name")
    distance = form.get("distance")
    moving_time = form.get("moving_time")
    start_date = form.get("start_date")
    activity_type = form.get("activity_type")
    polyline = form.get("polyline") or None
    # Validation de base
    try:
        distance_val = float(distance)
        moving_time_val = int(moving_time)
    except (TypeError, ValueError):
        return RedirectResponse(url="/activities/import", status_code=status.HTTP_302_FOUND)
    try:
        datetime.strptime(start_date, "%Y-%m-%d")
    except Exception:
        return RedirectResponse(url="/activities/import", status_code=status.HTTP_302_FOUND)
    db.create_activity(
        user_id=user["id"],
        source=source,
        external_id=external_id,
        name=name,
        distance=distance_val,
        moving_time=moving_time_val * 60,
        start_date=start_date,
        activity_type=activity_type,
        polyline=polyline,
    )
    return RedirectResponse(url=f"/profile/{user['username']}", status_code=status.HTTP_302_FOUND)


# --- Commentaires ---
@app.post("/training/{training_id}/comment")
async def add_comment(request: Request, training_id: int):
    """Ajoute un commentaire à un entraînement."""
    user = get_logged_in_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    form = await parse_form_data(request)
    content = form.get("content")
    if content and content.strip():
        db.create_comment(user_id=user["id"], training_id=training_id, content=content.strip())
        # Notifier le créateur de l'entraînement si différent
        training = db.get_training(training_id)
        if training and training["creator_id"] != user["id"]:
            message = f"{user['username']} a commenté votre entraînement '{training.get('title') or training['location']}'"
            link = f"/training/{training_id}"
            db.create_notification(training["creator_id"], message, link)
    return RedirectResponse(url=f"/training/{training_id}", status_code=status.HTTP_302_FOUND)


# --- Notifications ---
@app.get("/notifications", response_class=HTMLResponse)
async def view_notifications(request: Request):
    """Affiche la liste des notifications de l'utilisateur connecté."""
    user = get_logged_in_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    # Récupérer toutes les notifications (lues et non lues)
    notifications = db.list_notifications(user["id"], include_read=True)
    # Marquer comme lues
    db.mark_notifications_read(user["id"])
    return templates.TemplateResponse(
        "notifications.html",
        {
            "request": request,
            "notifications": notifications,
            "current_user": user,
        },
    )

# --- Connexions à des services tiers ---
@app.get("/connect/strava", response_class=HTMLResponse)
async def connect_strava(request: Request):
    user = get_logged_in_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    # Placeholder: dans une implémentation réelle, rediriger vers la page d'autorisation Strava
    return HTMLResponse(
        "<h1>Connexion Strava</h1><p>Cette fonctionnalité nécessite la mise en place d'un flux OAuth avec Strava.\n"
        "Vous devez définir les variables d'environnement STRAVA_CLIENT_ID et STRAVA_CLIENT_SECRET et\n"
        "implémenter la logique d'autorisation.</p>",
        status_code=200,
    )


@app.get("/connect/garmin", response_class=HTMLResponse)
async def connect_garmin(request: Request):
    user = get_logged_in_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    return HTMLResponse(
        "<h1>Connexion Garmin</h1><p>Cette fonctionnalité nécessite l'inscription à la programme développeur Garmin Connect.\n"
        "Après approbation, vous obtiendrez des identifiants et pourrez mettre en place le flux OAuth.</p>",
        status_code=200,
    )
