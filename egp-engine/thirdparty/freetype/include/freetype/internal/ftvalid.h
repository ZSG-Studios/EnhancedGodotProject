/****************************************************************************
 *
 * ftvalid.h
 *
 *   FreeType validation support (specification).
 *
 * Copyright (C) 2004-2026 by
 * David Turner, Robert Wilhelm, and Werner Lemberg.
 *
 * This file is part of the FreeType project, and may only be used,
 * modified, and distributed under the terms of the FreeType project
 * license, LICENSE.TXT.  By continuing to use, modify, or distribute
 * this file you indicate that you have read the license and
 * understand and accept it fully.
 *
 */


#ifndef FTVALID_H_
#define FTVALID_H_

#include <ft2build.h>
#include FT_CONFIG_STANDARD_LIBRARY_H   /* for ft_jmpbuf */

#include "compiler-macros.h"

FT_BEGIN_HEADER


  /*************************************************************************/
  /*************************************************************************/
  /*************************************************************************/
  /****                                                                 ****/
  /****                                                                 ****/
  /****                    V A L I D A T I O N                          ****/
  /****                                                                 ****/
  /****                                                                 ****/
  /*************************************************************************/
  /*************************************************************************/
  /*************************************************************************/

  /* handle to a validation object */
  typedef struct FT_ValidatorRec_ volatile*  FT_Validator;


  /**************************************************************************
   *
   * There are three distinct validation levels defined here:
   *
   * FT_VALIDATE_DEFAULT ::
   *   A table that passes this validation level can be used reliably by
   *   FreeType.  It generally means that all offsets have been checked to
   *   prevent out-of-bound reads, that array counts are correct, etc.
   *
   * FT_VALIDATE_TIGHT ::
   *   A table that passes this validation level can be used reliably and
   *   doesn't contain invalid data.  For example, a charmap table that
   *   returns invalid glyph indices will not pass, even though it can be
   *   used with FreeType in default mode (the library will simply return an
   *   error later when trying to load the glyph).
   *
   *   It also checks that fields which must be a multiple of 2, 4, or 8,
   *   don't have incorrect values, etc.
   *
   * FT_VALIDATE_PARANOID ::
   *   Only for font debugging.  Checks that a table follows the
   *   specification by 100%.  Very few fonts will be able to pass this level
   *   anyway but it can be useful for certain tools like font
   *   editors/converters.
   */
  typedef enum  FT_ValidationLevel_
  {
    FT_VALIDATE_DEFAULT = 0,
    FT_VALIDATE_TIGHT,
    FT_VALIDATE_PARANOID

  } FT_ValidationLevel;


  /* validator structure */
  typedef struct  FT_ValidatorRec_
  {
    ft_jmp_buf          jump_buffer; /* used for exception handling      */

    const FT_Byte*      base;        /* address of table in memory       */
    const FT_Byte*      limit;       /* `base' + sizeof(table) in memory */
    FT_ValidationLevel  level;       /* validation level                 */
    FT_Error            error;       /* error returned. 0 means success  */

#if defined( _MSC_VER ) && defined( _M_X64 )
    /* MSVC x64 declares `jmp_buf' 16-byte aligned (256 bytes); the     */
    /* fields above end at offset 280, so the compiler would add 8      */
    /* bytes of tail padding.  Name them so no implicit padding exists. */
    FT_Byte             tail_padding[8];
#endif

  } FT_ValidatorRec;

  /* Compile-time checks that the layout is the one without the */
  /* named padding: same size, alignment, and member offsets.   */
#define FT_VALIDATOR_LAYOUT_CHECK_( name, cond ) \
          typedef char  name[( cond ) ? 1 : -1]

#if defined( _MSC_VER ) && defined( _M_X64 )
  FT_VALIDATOR_LAYOUT_CHECK_( ft_validator_size_check_,
                              sizeof ( FT_ValidatorRec ) == 288 );
  FT_VALIDATOR_LAYOUT_CHECK_( ft_validator_align_check_,
                              __alignof( FT_ValidatorRec ) == 16 );
  FT_VALIDATOR_LAYOUT_CHECK_( ft_validator_jmp_check_,
                              offsetof( FT_ValidatorRec,
                                        jump_buffer ) == 0 );
  FT_VALIDATOR_LAYOUT_CHECK_( ft_validator_error_check_,
                              offsetof( FT_ValidatorRec, error ) == 276 );
  FT_VALIDATOR_LAYOUT_CHECK_( ft_validator_padding_check_,
                              offsetof( FT_ValidatorRec,
                                        tail_padding ) == 280 );
#elif defined( __GNUC__ ) && defined( __x86_64__ ) && \
      !defined( __ILP32__ ) && defined( __GLIBC__ )
  FT_VALIDATOR_LAYOUT_CHECK_( ft_validator_size_check_,
                              sizeof ( FT_ValidatorRec ) == 224 );
  FT_VALIDATOR_LAYOUT_CHECK_( ft_validator_align_check_,
                              __alignof__( FT_ValidatorRec ) == 8 );
  FT_VALIDATOR_LAYOUT_CHECK_( ft_validator_jmp_check_,
                              offsetof( FT_ValidatorRec,
                                        jump_buffer ) == 0 );
  FT_VALIDATOR_LAYOUT_CHECK_( ft_validator_error_check_,
                              offsetof( FT_ValidatorRec, error ) == 220 );
#endif

#define FT_VALIDATOR( x )  ( (FT_Validator)( x ) )


  FT_BASE( void )
  ft_validator_init( FT_Validator        valid,
                     const FT_Byte*      base,
                     const FT_Byte*      limit,
                     FT_ValidationLevel  level );

  /* Do not use this. It's broken and will cause your validator to crash */
  /* if you run it on an invalid font.                                   */
  FT_BASE( FT_Int )
  ft_validator_run( FT_Validator  valid );

  /* Sets the error field in a validator, then calls `longjmp' to return */
  /* to high-level caller.  Using `setjmp/longjmp' avoids many stupid    */
  /* error checks within the validation routines.                        */
  /*                                                                     */
  FT_BASE( void )
  ft_validator_error( FT_Validator  valid,
                      FT_Error      error );


  /* Calls ft_validate_error.  Assumes that the `valid' local variable */
  /* holds a pointer to the current validator object.                  */
  /*                                                                   */
#define FT_INVALID( _error )  FT_INVALID_( _error )
#define FT_INVALID_( _error ) \
          ft_validator_error( valid, FT_THROW( _error ) )

  /* called when a broken table is detected */
#define FT_INVALID_TOO_SHORT \
          FT_INVALID( Invalid_Table )

  /* called when an invalid offset is detected */
#define FT_INVALID_OFFSET \
          FT_INVALID( Invalid_Offset )

  /* called when an invalid format/value is detected */
#define FT_INVALID_FORMAT \
          FT_INVALID( Invalid_Table )

  /* called when an invalid glyph index is detected */
#define FT_INVALID_GLYPH_ID \
          FT_INVALID( Invalid_Glyph_Index )

  /* called when an invalid field value is detected */
#define FT_INVALID_DATA \
          FT_INVALID( Invalid_Table )


FT_END_HEADER

#endif /* FTVALID_H_ */


/* END */
