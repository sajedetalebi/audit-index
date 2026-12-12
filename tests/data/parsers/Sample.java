package com.example.sample;

public class SampleService {
    public String process(String input) {
        return input.trim();
    }

    public void query(String sql) throws Exception {
        java.sql.Statement stmt = null;
        stmt.execute(sql);
    }
}

enum Status {
    ACTIVE,
    INACTIVE
}
