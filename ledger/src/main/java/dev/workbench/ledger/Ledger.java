package dev.workbench.ledger;

import java.time.LocalDate;
import java.util.List;
import java.util.Optional;
import java.util.Objects;

import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import jakarta.validation.constraints.*;

@Service
public class Ledger {
    public record Request(@NotNull @Pattern(regexp="[A-Za-z0-9_-]{1,40}") String ticket,
                          @Min(1) @Max(1000000) int quantity, @NotNull LocalDate day) {}
    public record Slice(String batch, int units) {}
    public record Receipt(String sku, String ticket, int quantity, LocalDate day,
                          boolean cancelled, List<Slice> allocations) {}
    public record Lot(String batch, LocalDate expiry, int available, boolean hold) {}
    public static class Conflict extends RuntimeException {
        public Conflict(String reason) { super(reason); }
    }
    public static class Missing extends RuntimeException {}

    private final JdbcTemplate db;
    public Ledger(JdbcTemplate db) { this.db = db; }

    private void lockSku(String sku) {
        // Every writer takes this lock before touching a lot or checking a ticket.
        if (db.queryForList("SELECT code FROM sku WHERE code=? FOR UPDATE",
                String.class, sku).isEmpty()) throw new Missing();
    }

    private Optional<Receipt> lookup(String sku, String ticket) {
        var found = db.query("SELECT quantity,business_day,cancelled FROM reservation WHERE sku=? AND ticket=?",
            (rs,n) -> new Receipt(sku, ticket, rs.getInt(1), rs.getDate(2).toLocalDate(),
                                    rs.getBoolean(3), List.of()), sku, ticket);
        if (found.isEmpty()) return Optional.empty();
        var base = found.get(0);
        var slices = db.query("SELECT batch,quantity FROM allocation WHERE sku=? AND ticket=? ORDER BY batch",
            (rs,n) -> new Slice(rs.getString(1), rs.getInt(2)), sku, ticket);
        return Optional.of(new Receipt(sku, ticket, base.quantity, base.day, base.cancelled, slices));
    }

    @Transactional
    public Receipt reserve(String sku, Request req) {
        Objects.requireNonNull(req.day);
        if (req.quantity <= 0) throw new Conflict("Quantity must be positive");
        lockSku(sku);
        var existing = lookup(sku, req.ticket);
        if (existing.isPresent()) {
            var old = existing.get();
            if (old.quantity != req.quantity || !old.day.equals(req.day))
                throw new Conflict("Ticket already bound to a different request");
            return old;  // including the cancelled state; never resurrect a released reservation
        }
        var candidates = db.query("""
            SELECT batch,available FROM lot
            WHERE sku=? AND expiry>? AND NOT hold AND available>0
            ORDER BY expiry,batch
            """, (rs,n) -> new Slice(rs.getString(1), rs.getInt(2)), sku, req.day);
        db.update("INSERT INTO reservation(sku,ticket,quantity,business_day) VALUES(?,?,?,?)",
                  sku, req.ticket, req.quantity, req.day);
        int left = req.quantity;
        for (var candidate : candidates) {
            int used = Math.min(left, candidate.units);
            int rows = db.update("UPDATE lot SET available=available-? WHERE sku=? AND batch=? AND available>=?",
                                 used, sku, candidate.batch, used);
            if (rows != 1) throw new Conflict("Inventory changed");
            db.update("INSERT INTO allocation(sku,ticket,batch,quantity) VALUES(?,?,?,?)",
                      sku, req.ticket, candidate.batch, used);
            left -= used;
            if (left == 0) break;
        }
        // Unchecked exception rolls back both the ticket and every partial allocation.
        if (left != 0) throw new Conflict("Insufficient eligible stock");
        return lookup(sku, req.ticket).orElseThrow();
    }

    @Transactional
    public Receipt release(String sku, String ticket) {
        lockSku(sku);
        var current = lookup(sku, ticket).orElseThrow(Missing::new);
        if (!current.cancelled) {
            for (var s : current.allocations)
                db.update("UPDATE lot SET available=available+? WHERE sku=? AND batch=?", s.units, sku, s.batch);
            db.update("UPDATE reservation SET cancelled=TRUE WHERE sku=? AND ticket=?", sku, ticket);
        }
        return lookup(sku, ticket).orElseThrow();
    }

    public List<Lot> stock(String sku) {
        var result = db.query("SELECT batch,expiry,available,hold FROM lot WHERE sku=? ORDER BY expiry,batch",
            (rs,n) -> new Lot(rs.getString(1), rs.getDate(2).toLocalDate(), rs.getInt(3), rs.getBoolean(4)), sku);
        if (result.isEmpty()) throw new Missing();
        return result;
    }
}
