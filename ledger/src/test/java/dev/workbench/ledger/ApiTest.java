package dev.workbench.ledger;

import java.net.URI;
import java.net.http.*;
import java.net.http.HttpRequest.BodyPublishers;
import java.net.http.HttpResponse.BodyHandlers;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.server.LocalServerPort;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

@SpringBootTest(webEnvironment=SpringBootTest.WebEnvironment.RANDOM_PORT,
        properties="spring.datasource.url=jdbc:h2:mem:api")
class ApiTest {
    @LocalServerPort int port;
    final HttpClient http = HttpClient.newHttpClient();

    HttpResponse<String> call(String sku, String suffix, String body) throws Exception {
        var url = URI.create("http://127.0.0.1:"+port+"/api/stock/"+sku+suffix);
        var req = HttpRequest.newBuilder(url).header("Content-Type","application/json");
        if (body != null) req.POST(BodyPublishers.ofString(body));
        return http.send(req.build(),BodyHandlers.ofString());
    }
    @Test void exerciseHttpContract() throws Exception {
        var body = "{\"ticket\":\"R1\",\"day\":\"2027-01-01\",\"quantity\":9}";
        var path = "/reservations";
        assertEquals(404,call("BAD","",null).statusCode());
        assertEquals(400,call("RESIN",path,"{}").statusCode());
        assertEquals(400,call("RESIN",path,body.replace(":9",":0")).statusCode());
        var r = call("RESIN",path,body);
        assertEquals(200,r.statusCode());
        assertTrue(r.body().contains("L-02"));
        assertEquals(r.body(),call("RESIN",path,body).body());
        assertEquals(409,call("RESIN",path,body.replace(":9",":8")).statusCode());
        assertTrue(call("RESIN",path+"/R1/release","").body().contains("\"cancelled\":true"));
    }
}
