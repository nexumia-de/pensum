"""Days as Day Planner writes them, one format everywhere (#123): "6 Dec"
and "Sun, 6 Dec", with the year when it is not this year's. The names
and the order of the parts come from the app's language (the
translators' "{day} {month}"), not from the C library's locale, so a
heading, a row and a journey sentence always agree. No GTK."""
from pensum.i18n import N_, _
from pensum.store import dates

WEEKDAYS = (N_("Mon"), N_("Tue"), N_("Wed"), N_("Thu"), N_("Fri"), N_("Sat"), N_("Sun"))
MONTHS = (N_("Jan"), N_("Feb"), N_("Mar"), N_("Apr"), N_("May"), N_("Jun"), N_("Jul"),
          N_("Aug"), N_("Sep"), N_("Oct"), N_("Nov"), N_("Dec"))


def weekday(day):
    """"Sun" for a "YYYY-MM-DD" day."""
    return _(WEEKDAYS[dates.parse_day(day).weekday()])


def short_date(day, today=None):
    """"6 Dec"; "6 Dec 2027" when `today` is in another year."""
    value = dates.parse_day(day)
    # Translators: a date, {day} is the number of the day, {month} the
    # short month name ("6 Dec"; German "6. Dez.").
    text = _("{day} {month}").format(day=value.day, month=_(MONTHS[value.month - 1]))
    if today and value.year != dates.parse_day(today).year:
        text = _("{date} {year}").format(date=text, year=value.year)
    return text


def day_label(day, today=None):
    """"Sun, 6 Dec"; with the year when `today` is in another year."""
    # Translators: a day, {weekday} is the short weekday name ("Sun, 6 Dec").
    return _("{weekday}, {date}").format(weekday=weekday(day), date=short_date(day, today))
