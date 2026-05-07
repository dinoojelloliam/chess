#!/usr/bin/env python3
"""
Text-based chess game against the Stockfish engine.

Move format: UCI notation, for example:
  e2e4
  g1f3
  e7e8q   # promotion to queen

Commands:
  help    Show help
  board   Reprint board
  fen     Print current FEN
  undo    Undo your last move and Stockfish's reply
  quit    Exit
"""

from __future__ import annotations

import os
import shutil
import sys
from typing import Optional

import chess
import chess.engine


DEFAULT_STOCKFISH_PATHS = [
    os.environ.get("STOCKFISH_EXECUTABLE"),
    "stockfish",
    "/usr/games/stockfish",
    "/usr/local/bin/stockfish",
]


PIECE_TO_UNICODE = {
    "P": "♙", "N": "♘", "B": "♗", "R": "♖", "Q": "♕", "K": "♔",
    "p": "♟", "n": "♞", "b": "♝", "r": "♜", "q": "♛", "k": "♚",
}


def find_stockfish() -> str:
    for candidate in DEFAULT_STOCKFISH_PATHS:
        if not candidate:
            continue
        resolved = shutil.which(candidate) if os.path.basename(candidate) == candidate else candidate
        if resolved and os.path.exists(resolved):
            return resolved
    raise FileNotFoundError(
        "Could not find Stockfish. Install it or set STOCKFISH_EXECUTABLE=/path/to/stockfish."
    )


def print_board(board: chess.Board, unicode: bool = True, perspective: chess.Color = chess.WHITE) -> None:
    """Print the board from White's or Black's point of view."""
    print()

    if perspective == chess.BLACK:
        ranks = range(0, 8)       # Black sees rank 1 at the top, rank 8 at the bottom.
        files = range(7, -1, -1)  # Black sees h-file on the left, a-file on the right.
        file_labels = "h  g  f  e  d  c  b  a"
    else:
        ranks = range(7, -1, -1)
        files = range(8)
        file_labels = "a  b  c  d  e  f  g  h"

    for rank in ranks:
        row = [str(rank + 1)]
        for file in files:
            piece = board.piece_at(chess.square(file, rank))
            if piece is None:
                row.append("·")
            else:
                symbol = piece.symbol()
                row.append(PIECE_TO_UNICODE.get(symbol, symbol) if unicode else symbol)
        print("  ".join(row))
    print(f"   {file_labels}")
    print()


def parse_side(value: str) -> chess.Color:
    value = value.strip().lower()
    if value in {"w", "white"}:
        return chess.WHITE
    if value in {"b", "black"}:
        return chess.BLACK
    raise ValueError("Choose 'white' or 'black'.")


def get_engine_move(engine: chess.engine.SimpleEngine, board: chess.Board, skill: int, movetime_ms: int) -> chess.Move:
    # Stockfish skill level is 0..20 when supported by the installed engine.
    try:
        engine.configure({"Skill Level": skill})
    except chess.engine.EngineError:
        pass

    result = engine.play(board, chess.engine.Limit(time=movetime_ms / 1000.0))
    if result.move is None:
        raise RuntimeError("Stockfish did not return a move.")
    return result.move


def describe_game_end(board: chess.Board) -> str:
    outcome = board.outcome(claim_draw=True)
    if outcome is None:
        return "Game over."

    if outcome.winner is chess.WHITE:
        winner = "White wins"
    elif outcome.winner is chess.BLACK:
        winner = "Black wins"
    else:
        winner = "Draw"

    return f"{winner} by {outcome.termination.name.replace('_', ' ').lower()}."


def prompt_int(label: str, default: int, minimum: int, maximum: int) -> int:
    raw = input(f"{label} [{default}]: ").strip()
    if not raw:
        return default
    value = int(raw)
    if value < minimum or value > maximum:
        raise ValueError(f"Value must be between {minimum} and {maximum}.")
    return value


def print_help() -> None:
    print(__doc__.strip())


def main() -> int:
    try:
        stockfish_path = find_stockfish()
    except FileNotFoundError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print("Text Chess vs Stockfish")
    print(f"Using engine: {stockfish_path}")
    print("Enter moves in UCI format, e.g. e2e4, g1f3, e7e8q")
    print("Type 'help' for commands.\n")

    try:
        side = parse_side(input("Play as white or black? [white]: ").strip() or "white")
        skill = prompt_int("Stockfish skill level 0-20", default=10, minimum=0, maximum=20)
        movetime_ms = prompt_int("Engine thinking time in milliseconds", default=500, minimum=50, maximum=60000)
    except ValueError as exc:
        print(f"Invalid setup: {exc}", file=sys.stderr)
        return 1

    board = chess.Board()

    try:
        with chess.engine.SimpleEngine.popen_uci(stockfish_path) as engine:
            print_board(board, perspective=side)

            while not board.is_game_over(claim_draw=True):
                if board.turn != side:
                    engine_move = get_engine_move(engine, board, skill=skill, movetime_ms=movetime_ms)
                    san = board.san(engine_move)
                    board.push(engine_move)
                    print(f"Stockfish plays: {engine_move.uci()} ({san})")
                    print_board(board, perspective=side)
                    continue

                user_input = input("Your move> ").strip().lower()
                if not user_input:
                    continue
                if user_input in {"quit", "exit", "q"}:
                    print("Goodbye.")
                    return 0
                if user_input == "help":
                    print_help()
                    continue
                if user_input == "board":
                    print_board(board, perspective=side)
                    continue
                if user_input == "fen":
                    print(board.fen())
                    continue
                if user_input == "undo":
                    if len(board.move_stack) >= 2:
                        board.pop()
                        board.pop()
                        print("Undid your last move and Stockfish's reply.")
                    elif len(board.move_stack) == 1:
                        board.pop()
                        print("Undid last move.")
                    else:
                        print("Nothing to undo.")
                    print_board(board, perspective=side)
                    continue

                try:
                    move = chess.Move.from_uci(user_input)
                except ValueError:
                    print("Invalid move format. Use UCI, e.g. e2e4 or e7e8q.")
                    continue

                if move not in board.legal_moves:
                    print("Illegal move. Type 'board' to reprint the position.")
                    continue

                san = board.san(move)
                board.push(move)
                print(f"You played: {move.uci()} ({san})")
                print_board(board, perspective=side)

            print(describe_game_end(board))
            return 0

    except chess.engine.EngineTerminatedError:
        print("Error: Stockfish terminated unexpectedly.", file=sys.stderr)
        return 1
    except chess.engine.EngineError as exc:
        print(f"Engine error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
