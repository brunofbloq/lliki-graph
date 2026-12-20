# Project Overview

## Purpose and Scope

`lliki-graph` is a terminal visualizer for index-linked wiki trees. It offers
2D and text-mode 3D views built on Textual.

## Target and Architecture

The working tree defines a Python distribution named `lliki-graph` (0.1.0).
The `lliki-graph` console command enters the `lliki_graph` package through
`lliki_graph.cli:main`. See [[docs/development-workflow|Development Workflow and Commands]]
for environment requirements.

## Current Phase and Durable Constraints

**Needs validation:** HEAD contains the TypeScript/Bun/OpenTUI implementation.
In the reviewed working tree, the former TypeScript files are deleted and the
Python package and tests are untracked. This page describes that working tree,
not a confirmed migration. The intended implementation and release direction
remain unknown.

## Evidence

- `pyproject.toml`: project description, version, package and console entry point.
- Git status compared with HEAD: deleted TypeScript files and untracked Python sources and tests.
