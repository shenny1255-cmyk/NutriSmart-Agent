-- External references only; never insert web results into the expert-approved RAG store.
CREATE TABLE IF NOT EXISTS chat_external_citations (
    message_id BIGINT NOT NULL REFERENCES chat_messages(id) ON DELETE CASCADE,
    rank INTEGER NOT NULL CHECK (rank > 0),
    title TEXT NOT NULL,
    url TEXT NOT NULL,
    PRIMARY KEY (message_id, rank)
);
