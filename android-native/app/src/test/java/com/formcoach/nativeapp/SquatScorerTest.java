package com.formcoach.nativeapp;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertTrue;

import org.junit.Test;

public class SquatScorerTest {
    @Test
    public void perfectRepScores100() {
        SquatScorer.Result r = SquatScorer.score(92f, 30f, 2.0f);
        assertEquals(100f, r.score, 0.01f);
        assertTrue(r.advice.contains("达标"));
    }

    @Test
    public void tooDeepIsPenalized() {
        SquatScorer.Result r = SquatScorer.score(35f, 30f, 2.0f);
        assertEquals(50f, r.score, 0.01f);
        assertTrue(r.advice.contains("过深"));
    }

    @Test
    public void shallowIsPenalized() {
        SquatScorer.Result r = SquatScorer.score(120f, 30f, 2.0f);
        assertEquals(50f, r.score, 0.01f);
        assertTrue(r.advice.contains("深度不够"));
    }

    @Test
    public void torsoLeanIsPenalized() {
        SquatScorer.Result r = SquatScorer.score(92f, 60f, 2.0f);
        assertEquals(70f, r.score, 0.01f);
        assertTrue(r.advice.contains("前倾"));
    }

    @Test
    public void fastTempoIsPenalized() {
        SquatScorer.Result r = SquatScorer.score(92f, 30f, 0.6f);
        assertEquals(80f, r.score, 0.01f);
        assertTrue(r.advice.contains("过快"));
    }
}
