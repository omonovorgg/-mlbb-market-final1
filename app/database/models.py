from datetime import datetime
from sqlalchemy import BigInteger,String,Integer,DateTime,Boolean,Text,ForeignKey,Index
from sqlalchemy.orm import Mapped,mapped_column,relationship
from app.database.db import Base

class User(Base):
    __tablename__="users"
    id:Mapped[int]=mapped_column(Integer,primary_key=True,autoincrement=True)
    telegram_id:Mapped[int]=mapped_column(BigInteger,unique=True,index=True)
    username:Mapped[str|None]=mapped_column(String(64),nullable=True)
    first_name:Mapped[str|None]=mapped_column(String(128),nullable=True)
    mlbb_user_id:Mapped[str|None]=mapped_column(String(24),nullable=True)
    mlbb_zone_id:Mapped[str|None]=mapped_column(String(16),nullable=True)
    balance:Mapped[int]=mapped_column(Integer,default=0)
    diamonds:Mapped[int]=mapped_column(Integer,default=0)
    game_coins:Mapped[int]=mapped_column(Integer,default=500)
    vr_balance:Mapped[int]=mapped_column(Integer,default=0)
    lucky_discount:Mapped[int]=mapped_column(Integer,default=0)
    lucky_extra_spins:Mapped[int]=mapped_column(Integer,default=0)
    lucky_ad_credit:Mapped[int]=mapped_column(Integer,default=0)
    lucky_gift:Mapped[str|None]=mapped_column(String(128),nullable=True)
    giveaway_notified_id:Mapped[int]=mapped_column(Integer,default=0)
    status:Mapped[str]=mapped_column(String(16),default="active")
    ban_reason:Mapped[str|None]=mapped_column(Text,nullable=True)
    created_listings:Mapped[int]=mapped_column(Integer,default=0)
    sold_listings:Mapped[int]=mapped_column(Integer,default=0)
    purchases:Mapped[int]=mapped_column(Integer,default=0)
    total_spent:Mapped[int]=mapped_column(Integer,default=0)
    reports_count:Mapped[int]=mapped_column(Integer,default=0)
    registered_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.utcnow)
    listings=relationship("Listing",back_populates="user",foreign_keys="Listing.user_id")

class Admin(Base):
    __tablename__="admins"
    id:Mapped[int]=mapped_column(Integer,primary_key=True,autoincrement=True)
    telegram_id:Mapped[int]=mapped_column(BigInteger,unique=True,index=True)
    role:Mapped[str]=mapped_column(String(16),default="SUPPORT")
    added_by:Mapped[int|None]=mapped_column(BigInteger,nullable=True)
    created_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.utcnow)

class Listing(Base):
    __tablename__="listings"
    id:Mapped[int]=mapped_column(Integer,primary_key=True,autoincrement=True)
    user_id:Mapped[int]=mapped_column(ForeignKey("users.id"),index=True)
    current_rank:Mapped[str]=mapped_column(String(32));peak_rank:Mapped[str]=mapped_column(String(32))
    deal_type:Mapped[str]=mapped_column(String(16),default="SALE")
    hero_count:Mapped[int]=mapped_column(Integer);skin_count:Mapped[int]=mapped_column(Integer)
    win_rate:Mapped[str|None]=mapped_column(String(16),nullable=True)
    main_hero:Mapped[str|None]=mapped_column(String(128),nullable=True)
    collection_value:Mapped[int|None]=mapped_column(Integer,nullable=True)
    important_skins:Mapped[str]=mapped_column(Text,default="[]")
    account_links:Mapped[str]=mapped_column(Text);price:Mapped[int]=mapped_column(Integer)
    description:Mapped[str|None]=mapped_column(Text,nullable=True)
    status:Mapped[str]=mapped_column(String(16),default="DRAFT",index=True)
    free_edit_used:Mapped[bool]=mapped_column(Boolean,default=False);free_price_change_used:Mapped[bool]=mapped_column(Boolean,default=False)
    is_top:Mapped[bool]=mapped_column(Boolean,default=False)
    top_until:Mapped[datetime|None]=mapped_column(DateTime,nullable=True)
    top_last_ad_at:Mapped[datetime|None]=mapped_column(DateTime,nullable=True)
    marketplace_enabled:Mapped[bool]=mapped_column(Boolean,default=False,index=True)
    marketplace_vr_price:Mapped[int|None]=mapped_column(Integer,nullable=True)
    promo_level:Mapped[str]=mapped_column(String(16),default="NONE")
    promo_until:Mapped[datetime|None]=mapped_column(DateTime,nullable=True)
    created_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.utcnow)
    updated_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.utcnow,onupdate=datetime.utcnow)
    sold_at:Mapped[datetime|None]=mapped_column(DateTime,nullable=True);deleted_at:Mapped[datetime|None]=mapped_column(DateTime,nullable=True)
    user=relationship("User",back_populates="listings",foreign_keys=[user_id])
    media=relationship("ListingMedia",back_populates="listing",cascade="all, delete-orphan")
    channel_post=relationship("ChannelPost",back_populates="listing",uselist=False,cascade="all, delete-orphan")

class ListingMedia(Base):
    __tablename__="listing_media"
    id:Mapped[int]=mapped_column(Integer,primary_key=True,autoincrement=True)
    listing_id:Mapped[int]=mapped_column(ForeignKey("listings.id"),index=True)
    type:Mapped[str]=mapped_column(String(8));telegram_file_id:Mapped[str]=mapped_column(String(256));sort_order:Mapped[int]=mapped_column(Integer,default=0)
    listing=relationship("Listing",back_populates="media")

class Transaction(Base):
    __tablename__="transactions"
    id:Mapped[int]=mapped_column(Integer,primary_key=True,autoincrement=True)
    user_id:Mapped[int]=mapped_column(ForeignKey("users.id"),index=True)
    amount:Mapped[int]=mapped_column(Integer);type:Mapped[str]=mapped_column(String(32),index=True)
    status:Mapped[str]=mapped_column(String(16),default="success")
    description:Mapped[str|None]=mapped_column(Text,nullable=True)
    external_id:Mapped[str|None]=mapped_column(String(64),unique=True,nullable=True)
    related_listing_id:Mapped[int|None]=mapped_column(Integer,nullable=True);admin_id:Mapped[int|None]=mapped_column(BigInteger,nullable=True)
    created_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.utcnow,index=True)

class Payment(Base):
    __tablename__="payments"
    id:Mapped[int]=mapped_column(Integer,primary_key=True,autoincrement=True)
    user_id:Mapped[int]=mapped_column(ForeignKey("users.id"),index=True);amount:Mapped[int]=mapped_column(Integer)
    provider:Mapped[str]=mapped_column(String(64),default="manual");external_id:Mapped[str]=mapped_column(String(64),unique=True,index=True)
    status:Mapped[str]=mapped_column(String(16),default="pending")
    receipt_file_id:Mapped[str|None]=mapped_column(String(512),nullable=True);receipt_type:Mapped[str|None]=mapped_column(String(16),nullable=True)
    card_id:Mapped[int|None]=mapped_column(Integer,nullable=True)
    submitted_at:Mapped[datetime|None]=mapped_column(DateTime,nullable=True);confirmed_at:Mapped[datetime|None]=mapped_column(DateTime,nullable=True)
    confirmed_by:Mapped[int|None]=mapped_column(BigInteger,nullable=True);auto_confirmed:Mapped[bool]=mapped_column(Boolean,default=False)
    created_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.utcnow,index=True)
    updated_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.utcnow,onupdate=datetime.utcnow)

class Report(Base):
    __tablename__="reports"
    id:Mapped[int]=mapped_column(Integer,primary_key=True,autoincrement=True)
    reporter_id:Mapped[int]=mapped_column(ForeignKey("users.id"));target_user_id:Mapped[int|None]=mapped_column(ForeignKey("users.id"),nullable=True)
    listing_id:Mapped[int|None]=mapped_column(ForeignKey("listings.id"),nullable=True);reason:Mapped[str]=mapped_column(Text)
    status:Mapped[str]=mapped_column(String(16),default="open");created_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.utcnow)

class AdminLog(Base):
    __tablename__="admin_logs"
    id:Mapped[int]=mapped_column(Integer,primary_key=True,autoincrement=True);admin_telegram_id:Mapped[int]=mapped_column(BigInteger,index=True)
    action:Mapped[str]=mapped_column(String(64));target:Mapped[str|None]=mapped_column(String(128),nullable=True);details:Mapped[str|None]=mapped_column(Text,nullable=True)
    created_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.utcnow,index=True)

class Setting(Base):
    __tablename__="settings"
    key:Mapped[str]=mapped_column(String(64),primary_key=True);value:Mapped[str]=mapped_column(Text)

class PromoCode(Base):
    __tablename__="promo_codes"
    id:Mapped[int]=mapped_column(Integer,primary_key=True,autoincrement=True);code:Mapped[str]=mapped_column(String(32),unique=True,index=True)
    amount:Mapped[int]=mapped_column(Integer);usage_limit:Mapped[int]=mapped_column(Integer,default=1);used_count:Mapped[int]=mapped_column(Integer,default=0)
    expires_at:Mapped[datetime|None]=mapped_column(DateTime,nullable=True);active:Mapped[bool]=mapped_column(Boolean,default=True)
    created_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.utcnow)

class Card(Base):
    __tablename__="cards"
    id:Mapped[int]=mapped_column(Integer,primary_key=True,autoincrement=True);card_number:Mapped[str]=mapped_column(String(32))
    holder_name:Mapped[str]=mapped_column(String(128));bank_name:Mapped[str]=mapped_column(String(64),default="")
    active:Mapped[bool]=mapped_column(Boolean,default=True);created_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.utcnow)
    updated_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.utcnow,onupdate=datetime.utcnow)

class ChannelPost(Base):
    __tablename__="channel_posts"
    id:Mapped[int]=mapped_column(Integer,primary_key=True,autoincrement=True);listing_id:Mapped[int]=mapped_column(ForeignKey("listings.id"),unique=True)
    channel_id:Mapped[int]=mapped_column(BigInteger);message_id:Mapped[int]=mapped_column(Integer)
    created_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.utcnow);updated_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.utcnow,onupdate=datetime.utcnow)
    listing=relationship("Listing",back_populates="channel_post")

Index("ix_listing_status_top",Listing.status,Listing.is_top)


class MarketplaceOrder(Base):
    __tablename__="marketplace_orders"
    id:Mapped[int]=mapped_column(Integer,primary_key=True,autoincrement=True)
    listing_id:Mapped[int]=mapped_column(ForeignKey("listings.id"),index=True)
    buyer_id:Mapped[int]=mapped_column(ForeignKey("users.id"),index=True)
    seller_id:Mapped[int]=mapped_column(ForeignKey("users.id"),index=True)
    price_vr:Mapped[int]=mapped_column(Integer,default=0)
    price_som:Mapped[int]=mapped_column(Integer,default=0)
    discount_percent:Mapped[int]=mapped_column(Integer,default=0)
    payment_external_id:Mapped[str|None]=mapped_column(String(64),nullable=True,index=True)
    status:Mapped[str]=mapped_column(String(24),default="PENDING_PAYMENT",index=True)
    created_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.utcnow)
    confirmed_at:Mapped[datetime|None]=mapped_column(DateTime,nullable=True)


class Giveaway(Base):
    __tablename__="giveaways"
    id:Mapped[int]=mapped_column(Integer,primary_key=True,autoincrement=True)
    video_file_id:Mapped[str]=mapped_column(String(512))
    text:Mapped[str]=mapped_column(Text)
    media_type:Mapped[str]=mapped_column(String(16),default="video")
    target_channel_id:Mapped[str|None]=mapped_column(String(128),nullable=True)
    required_channels:Mapped[str]=mapped_column(Text,default="[]")
    post_message_id:Mapped[int|None]=mapped_column(Integer,nullable=True)
    active:Mapped[bool]=mapped_column(Boolean,default=True,index=True)
    created_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.utcnow,index=True)
    participants=relationship("GiveawayParticipant",back_populates="giveaway",cascade="all, delete-orphan")


class GiveawayParticipant(Base):
    __tablename__="giveaway_participants"
    id:Mapped[int]=mapped_column(Integer,primary_key=True,autoincrement=True)
    giveaway_id:Mapped[int]=mapped_column(ForeignKey("giveaways.id"),index=True)
    telegram_id:Mapped[int]=mapped_column(BigInteger,index=True)
    joined_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.utcnow,index=True)
    giveaway=relationship("Giveaway",back_populates="participants")

Index("uq_giveaway_participant", GiveawayParticipant.giveaway_id, GiveawayParticipant.telegram_id, unique=True)
