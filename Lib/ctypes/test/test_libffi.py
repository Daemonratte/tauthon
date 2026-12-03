"""The libffi bundled with Tauthon stays private to _ctypes."""
import os
import sys
import sysconfig
import unittest
from ctypes import CDLL, Structure, byref, c_char_p, c_void_p, cast
from ctypes.util import find_library
from test.script_helper import assert_python_ok
import _ctypes


def bundled_libffi():
    # setup.py links the bundled libffi into _ctypes everywhere but on
    # Windows (libffi_msvc) and macOS (the SDK's), unless configure was
    # given --with-system-ffi
    if sys.platform in ('win32', 'darwin'):
        return False
    config_args = sysconfig.get_config_var('CONFIG_ARGS') or ''
    return '--with-system-ffi' not in config_args


class Dl_info(Structure):
    _fields_ = [('dli_fname', c_char_p), ('dli_fbase', c_void_p),
                ('dli_sname', c_char_p), ('dli_saddr', c_void_p)]


def library_file(name, function):
    """The file of the shared library name, by dladdr() on one of its
    functions or else in LD_LIBRARY_PATH; LD_PRELOAD takes only
    a path with NetBSD's dynamic linker, whose dladdr() ctypes does not
    reach"""
    try:
        dladdr = CDLL(None).dladdr
    except AttributeError:
        pass
    else:
        info = Dl_info()
        if dladdr(cast(getattr(CDLL(name), function), c_void_p),
                  byref(info)):
            return info.dli_fname
    for directory in os.environ.get('LD_LIBRARY_PATH', '').split(os.pathsep):
        path = os.path.join(directory, name)
        if directory and os.path.exists(path):
            return path
    return None


@unittest.skipUnless(bundled_libffi(), 'needs the bundled libffi')
@unittest.skipUnless(hasattr(_ctypes, '__file__'),
                     'needs _ctypes as a shared library')
class BundledLibffiTest(unittest.TestCase):

    def test_functions_not_exported(self):
        lib = CDLL(_ctypes.__file__)
        for name in ('ffi_call', 'ffi_prep_cif', 'ffi_closure_alloc'):
            self.assertFalse(hasattr(lib, name), name)

    def test_other_libffi_loaded_first(self):
        # as in a program that loaded GLib, and with it the system's
        # libffi, before Python: _ctypes must still call its own libffi
        libffi = find_library('ffi')
        if libffi:
            libffi = library_file(libffi, 'ffi_call')
        if not libffi:
            self.skipTest('no other libffi found')
        if not find_library('c'):
            self.skipTest('could not find libc')
        code = '''if 1:
            from ctypes import *
            from ctypes.util import find_library
            libc = CDLL(find_library('c'))

            @CFUNCTYPE(c_int, POINTER(c_int), POINTER(c_int))
            def cmp_func(a, b):
                return a[0] - b[0]

            array = (c_int * 5)(5, 1, 99, 7, 33)
            libc.qsort(array, len(array), sizeof(c_int), cmp_func)
            print array[:]
            '''
        rc, out, err = assert_python_ok('-c', code, LD_PRELOAD=libffi)
        self.assertEqual(out.strip(), '[1, 5, 7, 33, 99]')


if __name__ == '__main__':
    unittest.main()
