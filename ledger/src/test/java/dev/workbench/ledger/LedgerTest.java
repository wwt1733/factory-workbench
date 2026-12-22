package dev.workbench.ledger;

import java.time.LocalDate;
import java.util.List;
import java.util.concurrent.*;
import java.util.stream.IntStream;
import java.util.function.IntFunction;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.test.context.jdbc.Sql;
import static org.junit.jupiter.api.Assertions.*;

@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.NONE)
@Sql(statements={"DELETE FROM allocation","DELETE FROM reservation","DELETE FROM lot","DELETE FROM sku",
    "INSERT INTO sku VALUES ('A'),('B')",
    "INSERT INTO lot VALUES ('A','old','2027-01-01',20,FALSE),('A','hold','2028-01-02',10,TRUE),"+
    "('A','z','2027-02-02',7,FALSE),('A','b','2027-02-02',5,FALSE),('A','a','2027-02-05',12,FALSE),"+
    "('B','x','2027-04-01',3,FALSE)"})
class LedgerTest {
    @Autowired Ledger ledger;
    private final LocalDate now = LocalDate.parse("2027-01-01");
    Ledger.Request req(String key,int n) { return new Ledger.Request(key,n,now); }
    private int available() { return ledger.stock("A").stream().mapToInt(Ledger.Lot::available).sum(); }

    @Test void skipHeldExpiredAndUseExpiryThenBatch() {
        var r = ledger.reserve("A",req("one",9));
        assertEquals(List.of(new Ledger.Slice("b",5),new Ledger.Slice("z",4)),r.allocations());
        assertEquals(45,available());
    }
    @Test void failingAfterPartialWritesRollsBackEveryTable() {
        var original = ledger.stock("A");
        assertThrows(Ledger.Conflict.class, () -> ledger.reserve("A",req("r",25)));
        assertEquals(original,ledger.stock("A"));
        assertThrows(Ledger.Missing.class, () -> ledger.release("A","r"));
        assertEquals(24,ledger.reserve("A",req("r",24)).quantity());
    }
    @Test void stockConservedAfterDoubleCancelAndLateRetry() {
        var original = ledger.stock("A");
        var body = req("R",20);
        var first = ledger.reserve("A",body);
        assertEquals(first,ledger.reserve("A",body));
        assertEquals(34,available());
        assertTrue(ledger.release("A","R").cancelled());
        assertTrue(ledger.release("A","R").cancelled());
        assertTrue(ledger.reserve("A",body).cancelled());
        assertEquals(original,ledger.stock("A"));
    }
    @Test void rejectTicketRebindingButAllowPerSkuReuse() {
        ledger.reserve("A",req("one",2));
        assertThrows(Ledger.Conflict.class, () -> ledger.reserve("A",req("one",3)));
        assertThrows(Ledger.Conflict.class, () ->
            ledger.reserve("A",new Ledger.Request("one",2,now.plusDays(1))));
        assertEquals(2,ledger.reserve("B",req("one",2)).quantity());
    }
    @Test void missingSkuOrTicket() {
        assertThrows(Ledger.Missing.class, () -> ledger.stock("UNKNOWN"));
        assertThrows(Ledger.Missing.class, () -> ledger.reserve("UNKNOWN",req("A",1)));
        assertThrows(Ledger.Missing.class, () -> ledger.release("A","missing"));
    }

    private int race(IntFunction<String> key) throws Exception {
        ExecutorService pool = Executors.newFixedThreadPool(8);
        CountDownLatch start = new CountDownLatch(1);
        try {
            var futures = IntStream.range(0,40).mapToObj(i -> pool.submit(() -> {
                start.await();
                try { ledger.reserve("A",req(key.apply(i),1)); return 1; }
                catch (Ledger.Conflict e) { return 0; }
            })).toList();
            start.countDown();
            int count = 0;
            for (var f : futures) count += f.get(15,TimeUnit.SECONDS);
            return count;
        } finally {
            pool.shutdownNow();
        }
    }
    @Test void distinctTicketsNeverOversell() throws Exception {
        assertEquals(24,race(i -> "T" + i));
        assertEquals(30,available());
    }
    @Test void concurrentRetriesAllocateExactlyOnce() throws Exception {
        assertEquals(40,race(i -> "retry"));
        assertEquals(53,available());
    }
}
