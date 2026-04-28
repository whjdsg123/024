from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, scoped_session
from contextlib import contextmanager
import config

engine = create_engine(config.DATABASE_URL, echo=config.DEBUG)
SessionFactory = sessionmaker(bind=engine)
Session = scoped_session(SessionFactory)


@contextmanager
def get_session():
    session = Session()
    try:
        yield session
        session.commit()
    except Exception as e:
        session.rollback()
        raise e
    finally:
        session.close()


def init_database():
    from models import Base
    Base.metadata.create_all(engine)
    print("Database tables created successfully.")


def drop_database():
    from models import Base
    Base.metadata.drop_all(engine)
    print("Database tables dropped successfully.")
