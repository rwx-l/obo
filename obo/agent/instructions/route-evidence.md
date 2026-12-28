When {{input:routes}} is supplied, each route is a possible order of model calls
found by static analysis. IDs identify prompts across routes. Each route marks
the selected prompt when known. A confirmed reference is explicit in code, an inferred one
relies on a convention, and an unknown one may hide another step. Routes can be
incomplete. Never assume a route ran or that alternative branches run together.
