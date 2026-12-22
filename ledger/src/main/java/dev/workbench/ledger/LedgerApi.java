package dev.workbench.ledger;

import java.util.List;
import java.util.Map;
import jakarta.validation.Valid;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/api/stock/{sku}")
public class LedgerApi {
    private final Ledger ledger;
    public LedgerApi(Ledger ledger) { this.ledger = ledger; }

    @GetMapping
    public List<Ledger.Lot> list(@PathVariable String sku) {
        return ledger.stock(sku);
    }
    @PostMapping("/reservations")
    public Ledger.Receipt create(@PathVariable String sku, @Valid @RequestBody Ledger.Request body) {
        return ledger.reserve(sku, body);
    }
    @PostMapping("/reservations/{ticket}/release")
    public Ledger.Receipt cancel(@PathVariable String sku, @PathVariable String ticket) {
        return ledger.release(sku, ticket);
    }
    @ExceptionHandler(Ledger.Conflict.class)
    @ResponseStatus(HttpStatus.CONFLICT)
    Map<String, String> conflict(Ledger.Conflict e) {
        return Map.of("error", e.getMessage());
    }
    @ExceptionHandler(Ledger.Missing.class)
    @ResponseStatus(HttpStatus.NOT_FOUND)
    Map<String, String> missing() {
        return Map.of("error", "Unknown SKU or ticket");
    }
}
