CREATE TABLE IF NOT EXISTS sku (code VARCHAR(24) PRIMARY KEY);
CREATE TABLE IF NOT EXISTS lot (
    sku VARCHAR(24) NOT NULL REFERENCES sku(code),
    batch VARCHAR(24) NOT NULL,
    expiry DATE NOT NULL,
    available INT NOT NULL CHECK (available >= 0),
    hold BOOLEAN NOT NULL,
    PRIMARY KEY (sku, batch)
);
CREATE TABLE IF NOT EXISTS reservation (
    sku VARCHAR(24) NOT NULL REFERENCES sku(code),
    ticket VARCHAR(40) NOT NULL,
    quantity INT NOT NULL CHECK (quantity > 0),
    business_day DATE NOT NULL,
    cancelled BOOLEAN NOT NULL DEFAULT FALSE,
    PRIMARY KEY(sku, ticket)
);
CREATE TABLE IF NOT EXISTS allocation (
    sku VARCHAR(24), ticket VARCHAR(40), batch VARCHAR(24),
    quantity INT NOT NULL CHECK (quantity > 0),
    PRIMARY KEY(sku, ticket, batch),
    FOREIGN KEY(sku, ticket) REFERENCES reservation(sku, ticket),
    FOREIGN KEY(sku, batch) REFERENCES lot(sku, batch)
);
CREATE INDEX IF NOT EXISTS fefo ON lot(sku, hold, expiry, batch);
