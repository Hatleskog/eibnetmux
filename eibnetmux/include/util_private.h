/*
 * eibnetmux - eibnet/ip multiplexer
 * Copyright (C) 2006-2008 Urs Zurbuchen <going_nuts@users.sourceforge.net>
 * 
 * This program is free software; you can redistribute it and/or modify
 * it under the terms of the GNU General Public License as published by
 * the Free Software Foundation; either version 3 of the License, or
 * (at your option) any later version.
 * 
 * This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU General Public License for more details.
 * 
 * You should have received a copy of the GNU General Public License
 * along with this program; if not, write to the Free Software
 * Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA  02111-1307  USA
 */
 
#ifndef UTIL_PRIVATE_H_
#define UTIL_PRIVATE_H_

#include <stdint.h>
#include <time.h>
#include <sys/time.h>

#undef free

typedef struct _sMemoryBlock {
        struct _sMemoryBlock    *next;
        struct _sMemoryBlock    *prev;
        void                    *module;
        struct timeval          timestamp;
        size_t                  size;
        char                    description[16];
        char                    magic[12];       // 'uzu_memory_'
} sMemoryBlock;

#define BLOCK_MAGIC "uzu_memory_"

#endif /* UTIL_PRIVATE_H_ */
