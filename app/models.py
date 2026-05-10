from datetime import datetime
from typing import Optional, List
from sqlalchemy import (
    Integer, String, Text, BigInteger, Boolean, DateTime,
    ForeignKey, JSON, func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base


class Clinic(Base):
    __tablename__ = "clinics"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    address: Mapped[Optional[str]] = mapped_column(Text)
    phone: Mapped[Optional[str]] = mapped_column(String(50))
    telegram_bot_token: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)

    # Telegram ID администратора — сюда приходят уведомления о новых записях
    admin_telegram_id: Mapped[Optional[int]] = mapped_column(BigInteger)
    # Хэш пароля для входа в веб-панель
    admin_password_hash: Mapped[Optional[str]] = mapped_column(String(255))

    # Часы работы клиники: {"mon": "9:00-18:00", "tue": "9:00-18:00", ...}
    working_hours: Mapped[dict] = mapped_column(JSON, default=dict)

    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    doctors: Mapped[List["Doctor"]] = relationship("Doctor", back_populates="clinic", cascade="all, delete-orphan")
    appointments: Mapped[List["Appointment"]] = relationship("Appointment", back_populates="clinic", cascade="all, delete-orphan")
    faq_items: Mapped[List["FAQ"]] = relationship("FAQ", back_populates="clinic", cascade="all, delete-orphan")
    patients: Mapped[List["Patient"]] = relationship("Patient", back_populates="clinic", cascade="all, delete-orphan")


class Doctor(Base):
    __tablename__ = "doctors"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    clinic_id: Mapped[int] = mapped_column(Integer, ForeignKey("clinics.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    specialization: Mapped[Optional[str]] = mapped_column(String(255))

    # Рабочие дни: ["mon", "tue", "wed", "thu", "fri"]
    working_days: Mapped[list] = mapped_column(JSON, default=list)
    # Рабочие часы: {"start": "09:00", "end": "17:00"}
    working_hours: Mapped[dict] = mapped_column(JSON, default=dict)
    # Длительность слота в минутах
    slot_duration_minutes: Mapped[int] = mapped_column(Integer, default=30)

    clinic: Mapped["Clinic"] = relationship("Clinic", back_populates="doctors")
    appointments: Mapped[List["Appointment"]] = relationship("Appointment", back_populates="doctor")


class Appointment(Base):
    __tablename__ = "appointments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    clinic_id: Mapped[int] = mapped_column(Integer, ForeignKey("clinics.id", ondelete="CASCADE"), nullable=False)
    doctor_id: Mapped[int] = mapped_column(Integer, ForeignKey("doctors.id", ondelete="CASCADE"), nullable=False)

    patient_name: Mapped[str] = mapped_column(String(255), nullable=False)
    patient_phone: Mapped[str] = mapped_column(String(50), nullable=False)
    patient_telegram_id: Mapped[Optional[int]] = mapped_column(BigInteger)

    appointment_datetime: Mapped[datetime] = mapped_column(DateTime, nullable=False)

    # scheduled / confirmed / cancelled / completed
    status: Mapped[str] = mapped_column(String(50), default="scheduled")

    reminder_24h_sent: Mapped[bool] = mapped_column(Boolean, default=False)
    reminder_2h_sent: Mapped[bool] = mapped_column(Boolean, default=False)

    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    clinic: Mapped["Clinic"] = relationship("Clinic", back_populates="appointments")
    doctor: Mapped["Doctor"] = relationship("Doctor", back_populates="appointments")


class FAQ(Base):
    __tablename__ = "faq"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    clinic_id: Mapped[int] = mapped_column(Integer, ForeignKey("clinics.id", ondelete="CASCADE"), nullable=False)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    answer: Mapped[str] = mapped_column(Text, nullable=False)

    clinic: Mapped["Clinic"] = relationship("Clinic", back_populates="faq_items")


class Patient(Base):
    __tablename__ = "patients"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    clinic_id: Mapped[int] = mapped_column(Integer, ForeignKey("clinics.id", ondelete="CASCADE"), nullable=False)
    telegram_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    name: Mapped[Optional[str]] = mapped_column(String(255))
    phone: Mapped[Optional[str]] = mapped_column(String(50))
    last_visit: Mapped[Optional[datetime]] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    clinic: Mapped["Clinic"] = relationship("Clinic", back_populates="patients")
