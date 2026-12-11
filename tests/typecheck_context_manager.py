from typing_extensions import assert_type

from shapefile import DbfWriter, Reader, Writer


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
