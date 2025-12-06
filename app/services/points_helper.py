from app.models.user_points import UserPoints

def add_points(db, user_id: int, points: float):
    user_points = db.query(UserPoints).filter_by(user_id=user_id).first()

    if not user_points:
        user_points = UserPoints(user_id=user_id, total_points=0)
        db.add(user_points)

    user_points.total_points += points
    db.commit()
    db.refresh(user_points)

    return user_points.total_points