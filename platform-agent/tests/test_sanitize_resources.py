"""Regression tests for Kubernetes resource-name protection in sanitization."""

import unittest
from unittest.mock import patch




class FakePresidioResponse:
    def __init__(self, entities):
        self._entities = entities

    def raise_for_status(self):
        return None

    def json(self):
        return self._entities


class SanitizeResourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        global agent
        import importlib
        agent = importlib.import_module("agent.sanitize")

    def test_kubernetes_resource_names_are_not_masked_as_people(self):
        pod_name = "orders-api-7cdfbf8747-btc6h"
        deployment_name = "orders-api"
        person = "John"
        text = f"pod {pod_name} from {deployment_name} failed after {person} logged in"
        entities = [
            {
                "entity_type": "PERSON",
                "start": text.index(pod_name),
                "end": text.index(pod_name) + len(pod_name),
            },
            {
                "entity_type": "PERSON",
                "start": text.index(deployment_name),
                "end": text.index(deployment_name) + len(deployment_name),
            },
            {
                "entity_type": "PERSON",
                "start": text.index(person),
                "end": text.index(person) + len(person),
            },
        ]

        with (
            patch.object(agent, "_resource_names", return_value={pod_name, deployment_name}),
            patch.object(agent.requests, "post", return_value=FakePresidioResponse(entities)),
        ):
            clean, spans, masked, protected = agent.sanitize(text)

        self.assertIn(pod_name, clean)
        self.assertIn(deployment_name, clean)
        self.assertNotIn(person, clean)
        self.assertIn("[PERSON]", clean)
        self.assertEqual(masked, 1)
        self.assertEqual(len(spans), 1)
        self.assertGreaterEqual(protected, 2)


if __name__ == "__main__":
    unittest.main()
