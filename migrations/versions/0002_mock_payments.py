"""Confirm paid bookings and cancel bookings with an atomic refund."""

from alembic import op

revision = "0002"
down_revision = "0001"


def upgrade() -> None:
    op.execute("""
        CREATE FUNCTION confirm_mock_payment() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            UPDATE bookings SET status = 'confirmed'
             WHERE id = NEW.booking_id AND status = 'pending'
               AND starts_at > clock_timestamp() AND total_amount = NEW.amount
               AND NEW.status = 'paid';
            IF NOT FOUND THEN
                RAISE EXCEPTION 'booking_not_payable' USING ERRCODE = 'WB001';
            END IF;
            RETURN NEW;
        END $$
    """)
    op.execute("""
        CREATE TRIGGER confirm_after_payment AFTER INSERT ON payments
        FOR EACH ROW EXECUTE FUNCTION confirm_mock_payment()
    """)
    op.execute("""
        CREATE PROCEDURE cancel_booking(p_id bigint) LANGUAGE plpgsql AS $$
        DECLARE
            target bookings%ROWTYPE;
            cancelled_time timestamptz;
        BEGIN
            SELECT * INTO STRICT target FROM bookings WHERE id = p_id FOR UPDATE;
            IF target.status = 'cancelled' THEN RETURN; END IF;
            cancelled_time := clock_timestamp();
            IF target.starts_at <= cancelled_time THEN
                RAISE EXCEPTION 'booking_already_started' USING ERRCODE = 'WB002';
            END IF;
            UPDATE payments SET status = 'refunded', refunded_at = cancelled_time
             WHERE booking_id = p_id AND status = 'paid';
            UPDATE bookings SET status = 'cancelled', cancelled_at = cancelled_time
             WHERE id = p_id;
        END $$
    """)


def downgrade() -> None:
    op.execute("DROP PROCEDURE cancel_booking(bigint)")
    op.execute("DROP TRIGGER confirm_after_payment ON payments")
    op.execute("DROP FUNCTION confirm_mock_payment()")
