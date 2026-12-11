"""
This module should be 'tested' by a type checker (ty or mypy).
It could easily be used by Pytest too in future, if test
functions or classes are added.
"""

from typing_extensions import assert_type

from shapefile import (
    DbfReader,
    DbfWriter,
    Reader,
    ShpReader,
    ShpWriter,
    ShxReader,
    ShxWriter,
    Writer,
)


def writer_context(writer: Writer) -> Writer:
    with writer as entered:
        assert_type(entered, Writer)
        return entered


def reader_context(reader: Reader) -> Reader:
    with reader as entered:
        assert_type(entered, Reader)
        return entered


def dbf_writer_context(writer: DbfWriter) -> DbfWriter:
    with writer as entered:
        assert_type(entered, DbfWriter)
        return entered


def dbf_reader_context(reader: DbfReader) -> DbfReader:
    with reader as entered:
        assert_type(entered, DbfReader)
        return entered


def shx_writer_context(writer: ShxWriter) -> ShxWriter:
    with writer as entered:
        assert_type(entered, ShxWriter)
        return entered


def shx_reader_context(reader: ShxReader) -> ShxReader:
    with reader as entered:
        assert_type(entered, ShxReader)
        return entered


def shp_writer_context(writer: ShpWriter) -> ShpWriter:
    with writer as entered:
        assert_type(entered, ShpWriter)
        return entered


def shp_reader_context(reader: ShpReader) -> ShpReader:
    with reader as entered:
        assert_type(entered, ShpReader)
        return entered
