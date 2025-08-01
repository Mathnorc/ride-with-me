"""
database.py
---------------

Ce module fournit des fonctions utilitaires pour interagir avec une base de
de données SQLite. L'application Web `main.py` s'appuie sur ces fonctions
pour persister les utilisateurs, les entraînements, les participations,
les abonnements et les activités importées.

La base de données est initialisée au démarrage de l'application via
`init_db()`. Chaque fonction ouvre une connexion temporaire vers le fichier
SQLite, exécute la requête puis ferme la connexion afin de limiter les
risques de verrouillage. SQLite gère les transactions de façon
acceptionnelle, ce qui convient pour une application de démonstration.

Structure des tables :

* `users`          — informations de base de chaque membre
* `followers`      — relations d'abonnement entre utilisateurs
* `trainings`      — entraînements proposés
* `participations` — inscription des utilisateurs aux entraînements
* `activities`     — activités importées par les utilisateurs

Les mots de passe sont stockés sous forme de hachage salé. La fonction
`hash_password()` combine un sel aléatoire avec le mot de passe en clair
et renvoie une chaîne au format `salt$hash`. La vérification se fait
grâce à `verify_password()` qui recalcule le hachage avec le sel
stocké.
"""

import os
import sqlite3
import hashlib
import secrets
from datetime import datetime
from typing import Optional, Dict, List, Any


DB_PATH = os.path.join(os.path.dirname(__file__), "ride_with_me.db")


def get_connection() -> sqlite3.Connection:
    """Renvoie une nouvelle connexion à la base de données.

    Le paramètre `detect_types=sqlite3.PARSE_DECLTYPES` permet de
    transformer automatiquement les champs DATE en objets `datetime` lors de
    la récupération. La méthode `row_factory` est configurée pour
    retourner des dictionnaires plutôt que des tuples.
    """
    conn = sqlite3.connect(DB_PATH, detect_types=sqlite3.PARSE_DECLTYPES)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """Crée les tables de la base de données si elles n'existent pas."""
    conn = get_connection()
    cur = conn.cursor()
    # Table des utilisateurs
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            city TEXT,
            bio TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    # Table des relations d'abonnement
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS followers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            follower_id INTEGER NOT NULL,
            followed_id INTEGER NOT NULL,
            UNIQUE(follower_id, followed_id),
            FOREIGN KEY(follower_id) REFERENCES users(id) ON DELETE CASCADE,
            FOREIGN KEY(followed_id) REFERENCES users(id) ON DELETE CASCADE
        )
        """
    )
    # Table des entraînements
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS trainings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            creator_id INTEGER NOT NULL,
            title TEXT,
            location TEXT NOT NULL,
            date TEXT NOT NULL,
            time TEXT NOT NULL,
            distance REAL NOT NULL,
            difficulty TEXT NOT NULL,
            max_participants INTEGER NOT NULL,
            route_link TEXT,
            description TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(creator_id) REFERENCES users(id) ON DELETE CASCADE
        )
        """
    )
    # Table des participations
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS participations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            training_id INTEGER NOT NULL,
            UNIQUE(user_id, training_id),
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,
            FOREIGN KEY(training_id) REFERENCES trainings(id) ON DELETE CASCADE
        )
        """
    )
    # Table des activités importées
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS activities (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            source TEXT NOT NULL,
            external_id TEXT,
            name TEXT,
            distance REAL,
            moving_time INTEGER,
            start_date TEXT,
            activity_type TEXT,
            polyline TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
        )
        """
    )
    # Table des commentaires sur les entraînements
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS comments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            training_id INTEGER NOT NULL,
            content TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,
            FOREIGN KEY(training_id) REFERENCES trainings(id) ON DELETE CASCADE
        )
        """
    )
    # Table des notifications
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS notifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            message TEXT NOT NULL,
            link TEXT,
            is_read INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
        )
        """
    )
    conn.commit()
    conn.close()


def hash_password(password: str) -> str:
    """Génère un hachage sécurisé pour un mot de passe.

    La fonction utilise `hashlib.pbkdf2_hmac` avec l'algorithme SHA256 et
    un sel aléatoire. Le résultat est encodé en hexadécimal et retourné
    sous la forme `sel$hachage`.
    """
    salt = secrets.token_hex(16)
    pwd_hash = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt.encode('utf-8'), 100_000)
    return f"{salt}${pwd_hash.hex()}"


def verify_password(stored_password: str, provided_password: str) -> bool:
    """Vérifie qu'un mot de passe correspond au hachage stocké."""
    try:
        salt, pwd_hash_hex = stored_password.split('$', 1)
    except ValueError:
        return False
    new_hash = hashlib.pbkdf2_hmac('sha256', provided_password.encode('utf-8'), salt.encode('utf-8'), 100_000)
    return secrets.compare_digest(new_hash.hex(), pwd_hash_hex)


def create_user(username: str, email: str, password: str, city: Optional[str] = None, bio: Optional[str] = None) -> Optional[int]:
    """Crée un nouvel utilisateur et renvoie son identifiant.

    Retourne `None` en cas de collision sur le nom d'utilisateur ou l'email.
    """
    password_hash = hash_password(password)
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            "INSERT INTO users (username, email, password_hash, city, bio) VALUES (?, ?, ?, ?, ?)",
            (username, email, password_hash, city, bio)
        )
        conn.commit()
        user_id = cur.lastrowid
    except sqlite3.IntegrityError:
        user_id = None
    finally:
        conn.close()
    return user_id


def get_user_by_username(username: str) -> Optional[Dict[str, Any]]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM users WHERE username = ?", (username,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def get_user_by_id(user_id: int) -> Optional[Dict[str, Any]]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM users WHERE id = ?", (user_id,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def authenticate_user(username: str, password: str) -> Optional[Dict[str, Any]]:
    """Vérifie les identifiants et renvoie l'utilisateur si correct, sinon None."""
    user = get_user_by_username(username)
    if user and verify_password(user['password_hash'], password):
        return user
    return None


def list_trainings(city: Optional[str] = None) -> List[Dict[str, Any]]:
    """Retourne la liste des entraînements, éventuellement filtrés par ville."""
    conn = get_connection()
    cur = conn.cursor()
    if city:
        cur.execute("SELECT * FROM trainings WHERE location LIKE ? ORDER BY date, time", (city + '%',))
    else:
        cur.execute("SELECT * FROM trainings ORDER BY date, time")
    rows = cur.fetchall()
    conn.close()
    return [dict(row) for row in rows]


def create_training(creator_id: int, title: str, location: str, date: str, time: str, distance: float, difficulty: str, max_participants: int, route_link: Optional[str], description: Optional[str]) -> int:
    """Insère un nouvel entraînement dans la base."""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        """INSERT INTO trainings
        (creator_id, title, location, date, time, distance, difficulty, max_participants, route_link, description)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (creator_id, title, location, date, time, distance, difficulty, max_participants, route_link, description)
    )
    conn.commit()
    training_id = cur.lastrowid
    conn.close()
    return training_id


def get_training(training_id: int) -> Optional[Dict[str, Any]]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM trainings WHERE id = ?", (training_id,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def get_training_participants(training_id: int) -> List[Dict[str, Any]]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "SELECT u.* FROM users u JOIN participations p ON u.id = p.user_id WHERE p.training_id = ?",
        (training_id,)
    )
    rows = cur.fetchall()
    conn.close()
    return [dict(row) for row in rows]


def count_participants(training_id: int) -> int:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM participations WHERE training_id = ?", (training_id,))
    count = cur.fetchone()[0]
    conn.close()
    return count


def join_training(training_id: int, user_id: int) -> bool:
    """Inscrit un utilisateur à un entraînement si des places sont disponibles.

    Retourne True en cas de succès, False sinon.
    """
    training = get_training(training_id)
    if not training:
        return False
    # Vérifier si déjà inscrit
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT 1 FROM participations WHERE training_id = ? AND user_id = ?", (training_id, user_id))
    if cur.fetchone():
        conn.close()
        return False
    # Vérifier la capacité
    cur.execute("SELECT COUNT(*) FROM participations WHERE training_id = ?", (training_id,))
    current_count = cur.fetchone()[0]
    if current_count >= training['max_participants']:
        conn.close()
        return False
    # Inscription
    cur.execute("INSERT INTO participations (user_id, training_id) VALUES (?, ?)", (user_id, training_id))
    conn.commit()
    conn.close()
    return True


def leave_training(training_id: int, user_id: int) -> None:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM participations WHERE training_id = ? AND user_id = ?", (training_id, user_id))
    conn.commit()
    conn.close()


def follow_user(follower_id: int, followed_id: int) -> None:
    if follower_id == followed_id:
        return
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            "INSERT INTO followers (follower_id, followed_id) VALUES (?, ?)",
            (follower_id, followed_id)
        )
        conn.commit()
    except sqlite3.IntegrityError:
        pass
    finally:
        conn.close()


def unfollow_user(follower_id: int, followed_id: int) -> None:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "DELETE FROM followers WHERE follower_id = ? AND followed_id = ?",
        (follower_id, followed_id)
    )
    conn.commit()
    conn.close()


def is_following(follower_id: int, followed_id: int) -> bool:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "SELECT 1 FROM followers WHERE follower_id = ? AND followed_id = ?",
        (follower_id, followed_id)
    )
    result = cur.fetchone()
    conn.close()
    return bool(result)


def get_followers(user_id: int) -> List[Dict[str, Any]]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "SELECT u.* FROM users u JOIN followers f ON u.id = f.follower_id WHERE f.followed_id = ?",
        (user_id,)
    )
    rows = cur.fetchall()
    conn.close()
    return [dict(row) for row in rows]


def get_following(user_id: int) -> List[Dict[str, Any]]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "SELECT u.* FROM users u JOIN followers f ON u.id = f.followed_id WHERE f.follower_id = ?",
        (user_id,)
    )
    rows = cur.fetchall()
    conn.close()
    return [dict(row) for row in rows]


def create_activity(user_id: int, source: str, external_id: str, name: str, distance: float, moving_time: int, start_date: str, activity_type: str, polyline: Optional[str]) -> int:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        """INSERT INTO activities (user_id, source, external_id, name, distance, moving_time, start_date, activity_type, polyline)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (user_id, source, external_id, name, distance, moving_time, start_date, activity_type, polyline)
    )
    conn.commit()
    activity_id = cur.lastrowid
    conn.close()
    return activity_id


def get_user_activities(user_id: int) -> List[Dict[str, Any]]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM activities WHERE user_id = ? ORDER BY start_date DESC", (user_id,))
    rows = cur.fetchall()
    conn.close()
    return [dict(row) for row in rows]


# --- Commentaires ---
def create_comment(user_id: int, training_id: int, content: str) -> int:
    """Ajoute un commentaire à un entraînement et renvoie son identifiant."""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO comments (user_id, training_id, content) VALUES (?, ?, ?)",
        (user_id, training_id, content),
    )
    conn.commit()
    comment_id = cur.lastrowid
    conn.close()
    return comment_id


def list_comments(training_id: int) -> List[Dict[str, Any]]:
    """Retourne la liste des commentaires d'un entraînement, par ordre chronologique."""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "SELECT c.*, u.username FROM comments c JOIN users u ON c.user_id = u.id WHERE c.training_id = ? ORDER BY c.created_at ASC",
        (training_id,),
    )
    rows = cur.fetchall()
    conn.close()
    return [dict(row) for row in rows]


# --- Notifications ---
def create_notification(user_id: int, message: str, link: Optional[str] = None) -> int:
    """Crée une notification pour un utilisateur."""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO notifications (user_id, message, link) VALUES (?, ?, ?)",
        (user_id, message, link),
    )
    conn.commit()
    notification_id = cur.lastrowid
    conn.close()
    return notification_id


def list_notifications(user_id: int, include_read: bool = False) -> List[Dict[str, Any]]:
    """Retourne la liste des notifications d'un utilisateur. Par défaut, seules les non lues sont retournées."""
    conn = get_connection()
    cur = conn.cursor()
    if include_read:
        cur.execute(
            "SELECT * FROM notifications WHERE user_id = ? ORDER BY created_at DESC",
            (user_id,),
        )
    else:
        cur.execute(
            "SELECT * FROM notifications WHERE user_id = ? AND is_read = 0 ORDER BY created_at DESC",
            (user_id,),
        )
    rows = cur.fetchall()
    conn.close()
    return [dict(row) for row in rows]


def mark_notifications_read(user_id: int) -> None:
    """Marque toutes les notifications d'un utilisateur comme lues."""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("UPDATE notifications SET is_read = 1 WHERE user_id = ?", (user_id,))
    conn.commit()
    conn.close()
