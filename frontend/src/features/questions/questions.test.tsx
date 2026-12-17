import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { AppRoute } from "@/lib/routing";
import { mockFetch, parent, renderApp, teacher } from "@/test/utils";
import type { AskResult, TopicsResponse } from "./api";
import { AskPage } from "./AskPage";
import { TopicsCard } from "./TopicsCard";

const NO_SCORES = /\d+\s*%|\bscore\b|\bpoints\b/i;

const leaves: AskResult = {
  route: "answer",
  language: "en",
  review_status: "sample",
  answer: {
    key: "leaves_fall",
    version: 1,
    topic: "nature",
    title: "Why do leaves fall from the trees?",
    text: "In autumn the days get shorter and colder.",
    follow_up: "What colours can you see on the leaves outside?",
    try_together: "Go outside and collect three leaves.",
  },
  script: null,
  topics_enabled: true,
  topic_noted: true,
};

const topicsOn: TopicsResponse = { enabled: true, enabled_at: "2026-12-01T10:00:00Z", enabled_by_role: "parent", topics: [] };

describe("Ask", () => {
  it("answers from the curated set and notes the topic only when ticked", async () => {
    const bodies: Record<string, unknown>[] = [];
    mockFetch({
      "GET /api/children": { body: { children: [{ id: "c1", name: "Adam" }] } },
      "GET /api/children/c1/question-topics": { body: topicsOn },
      "POST /api/questions/ask": (init) => {
        bodies.push(JSON.parse(String(init?.body)));
        return { body: leaves };
      },
    });
    const routes: AppRoute[] = [{ path: "/ask", element: <AskPage /> }];
    renderApp({ routes, url: "/ask", user: teacher });

    await screen.findByRole("option", { name: "Adam" });
    fireEvent.change(screen.getByLabelText("Which child is asking?"), { target: { value: "c1" } });
    fireEvent.click(await screen.findByRole("checkbox", { name: "Note the topic for Adam" }));
    fireEvent.change(screen.getByPlaceholderText(/For example/), { target: { value: "Why do leaves fall?" } });
    fireEvent.click(screen.getByRole("button", { name: "Ask" }));

    const card = await screen.findByTestId("ask-answer");
    expect(within(card).getByText(leaves.answer!.title)).toBeTruthy();
    expect(within(card).getByText(leaves.answer!.try_together)).toBeTruthy();
    expect(within(card).getByTestId("topic-noted")).toBeTruthy();
    expect(bodies[0]).toEqual({ question: "Why do leaves fall?", language: "en", child_id: "c1", note_topic: true });
    expect(document.body.textContent).not.toMatch(NO_SCORES);
  });

  it("shows the fixed script and the note for the adult, without a child", async () => {
    const bodies: Record<string, unknown>[] = [];
    mockFetch({
      "GET /api/children": { body: { children: [] } },
      "POST /api/questions/ask": (init) => {
        bodies.push(JSON.parse(String(init?.body)));
        return {
          body: {
            ...leaves,
            route: "own_health",
            answer: null,
            script: { text: "That's an important question.", for_adult: "This tool does not answer health questions." },
            topics_enabled: false,
            topic_noted: false,
          },
        };
      },
    });
    renderApp({ routes: [{ path: "/ask", element: <AskPage /> }], url: "/ask", user: parent });
    fireEvent.change(screen.getByPlaceholderText(/For example/), { target: { value: "Why am I sick?" } });
    fireEvent.click(screen.getByRole("button", { name: "Ask" }));
    expect((await screen.findByTestId("for-adult")).textContent).toContain("does not answer health questions");
    expect(screen.getByText("That's an important question.")).toBeTruthy();
    expect(screen.queryByTestId("topic-noted")).toBeNull();
    expect(bodies[0]).toEqual({ question: "Why am I sick?", language: "en" });
  });
});

describe("Question topics", () => {
  it("is off until switched on, and switching off asks first", async () => {
    let state: TopicsResponse = { enabled: false, enabled_at: null, enabled_by_role: null, topics: [] };
    const puts: unknown[] = [];
    mockFetch({
      "GET /api/children/c1/question-topics": () => ({ body: state }),
      "PUT /api/children/c1/question-topics/consent": (init) => {
        const b = JSON.parse(String(init?.body)) as { enabled: boolean };
        puts.push(b);
        state = b.enabled
          ? { ...topicsOn, topics: [{ topic: "nature", notes: 3, days: 2, last_asked_on: "2026-12-10", status: "emerging", in_profile: false }] }
          : { enabled: false, enabled_at: null, enabled_by_role: null, topics: [] };
        return { body: state };
      },
    });
    renderApp({ routes: [{ path: "/x", element: <TopicsCard childId="c1" childName="Adam" /> }], url: "/x", user: parent });
    fireEvent.click(await screen.findByRole("button", { name: "Switch on (with the family's agreement)" }));
    expect(await screen.findByText("Growing interest")).toBeTruthy();
    expect(screen.getByText(/Came up on 2 days/)).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Switch off and delete all topics" }));
    expect(screen.getByText("Delete all topics and switch off?")).toBeTruthy();
    expect(puts).toHaveLength(1);
    const buttons = screen.getAllByRole("button", { name: "Switch off and delete all topics" });
    fireEvent.click(buttons[0]!);
    await waitFor(() => expect(puts).toEqual([{ enabled: true }, { enabled: false }]));
    expect(await screen.findByRole("button", { name: "Switch on (with the family's agreement)" })).toBeTruthy();
    expect(document.body.textContent).not.toMatch(NO_SCORES);
  });
});
